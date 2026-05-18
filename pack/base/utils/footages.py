import numpy as np
import pandas as pd
from loguru import logger
from typing import Dict, List
from stockbot import Config, ShutterstockContentExtractor, AdobeContentExtractor, MediaPoolContentExtractor, \
    PipelineFactory, PipelineType
from ..models import ContentTypeChoices
from .database import get_licensed_footages, create_footage_db_entries, add_color_similarity_score, add_total_score
from .affinities import prepare_affinity_keywords_mapping, prepare_affinity_descriptions

def prepare_df(df: pd.DataFrame) -> pd.DataFrame:
    """Harmonize column names between dataframes from different stock providers
       and drop unnecessary columns.

    Args:
        df: Dataframe returned by get_assets_by_keywords().

    Returns:
        Dataframe with columns:
        ['id', 'description', 'small_thumb_url',
        'thumb_url', 'preview_url', 'details_url'].

    """
    logger.info(f"Preparing dataframe: {df}")
    if len(df) == 0:
        return df
    if 'details_url' not in df.columns:  # Shutterstock
        if 'small_thumb_width' in df.columns:  # images
            df['details_url'] = 'https://enterprise.shutterstock.com/image-photo/' + df['id']
        else:
            df['details_url'] = 'https://enterprise.shutterstock.com/video/clip-' + df['id']
    df = df.rename(columns={
        # Shutterstock
        'assets.small_thumb.url': 'small_thumb_url',
        'assets.huge_thumb.url': 'thumb_url',
        'assets.small_thumb.width': 'small_thumb_width',
        'assets.small_thumb.height': 'small_thumb_height',
        'assets.huge_thumb.width': 'thumb_width',
        'assets.huge_thumb.height': 'thumb_height',
        'assets.thumb_jpg.url': 'thumb_url',
        'assets.thumb_mp4.url': 'preview_url',
        # Adobe
        'thumbnail_110_url': 'small_thumb_url',
        'thumbnail_240_url': 'thumb_url',
        'comp_url': 'preview_url',
        'title': 'description',
    })

    if 'small_thumb_width' in df.columns:  # Shutterstock images
        df = df[['id', 'description', 'small_thumb_url', 'thumb_url', 'small_thumb_width',
                 'small_thumb_height', 'thumb_width', 'thumb_height', 'details_url']]
        df['preview_url'] = df['thumb_url']
    else:
        if 'small_thumb_url' not in df.columns:  # Shutterstock videos
            df['small_thumb_url'] = df['thumb_url']
        df = df[['id', 'description', 'small_thumb_url', 'thumb_url', 'preview_url', 'details_url']]
    df = df[df.thumb_url.notna()]
    logger.info(f"Dataframe prepared: {df}")
    return df


def filter_stock_results(df: pd.DataFrame, affinity_desc: str, n: int) -> pd.DataFrame:
    """Sort stock results by how well they match the given profile, using text similarity score.

    Return top n results.

    Args:
        df: Dataframe with stock results.
        affinity_desc:  Affinity / profile description to compare the assets to.
        n: Number of top assets to return.

    Returns:
        Sorted dataframe with n top scoring assets.

    """
    if len(df) == 0:
        return df
    df = df.drop_duplicates(subset=['id']).reset_index(drop=True)
    description_is_empty = df.description == ''
    if any(description_is_empty):
        logger.info(f"Footages with empty descriptions found. They will be rated with relevance_score=0. "
                    f"{df[description_is_empty]}.")
        df.loc[description_is_empty, 'description'] = 'WallE temp description'

    processing_pipeline = PipelineFactory()(PipelineType.TEXT_PROCESSING)
    sim_scores = processing_pipeline(affinity_desc, list(df.description))
    sim_scores = np.array(sim_scores)
    sim_scores[description_is_empty] = 0
    df['score'] = sim_scores
    df_filtered = df.sort_values('score', ascending=False)[:n]
    logger.info(f"Removing {len(df) - n} worst matched footages. {n} footages left, with lowest score={df_filtered.score.iloc[-1]}.")
    return df_filtered


def get_footages_per_affinity(
        affinity_keywords: Dict[str, List[str]],
        affinity_descriptions: Dict[str, str],
        stock_provider: str,
        user_params: Dict = None) -> Dict[str, pd.DataFrame]:
    """Extract the best footages for each of the given affinities.

    Run a separate query for each keyword associated with an affinity.
    Then, combine the results and filter them, leaving only assets with
    the highest relevance score.

    Args:
        affinity_keywords: Dictionary with a keyword list for each affinity.
        affinity_descriptions: Dictionary with a description for each affinity.
        stock_provider: One of ["shutterstock", "adobe", "mediapool"].
        user_params: Dictionary with additional search parameters.

    Returns:
        Dictionary with a results dataframe for each affinity.

    """

    def simplify_keywords(affinity_keywords: Dict[str, List[str]]) -> Dict[str, List[str]]:
        """Returns only single keyword per affinity
        TODO: decide what to do with this!
        """
        return affinity_keywords
        # return {affinity: [keywords[0]] for affinity, keywords in affinity_keywords.items()}

    general_config = Config("base/configs/StockBot_config.yml")
    config = Config(f"base/configs/{stock_provider}_extraction.yml")
    match stock_provider:
        case "shutterstock":
            extractor = ShutterstockContentExtractor(config)
        case "adobe":
            extractor = AdobeContentExtractor(config)
        case "mediapool":
            extractor = MediaPoolContentExtractor(config)

    if not user_params:
        user_params = {}
    params = general_config.default_params
    params.update(config.default_params)
    params.update(user_params)

    simplified_keywords = simplify_keywords(affinity_keywords)
    logger.info(f"Simplified keywords {simplified_keywords}")

    results_dict = {}
    for affinity, keywords in simplified_keywords.items():
        stock_dfs = []
        # separate query for each keyword -> combining the results
        for keyword in keywords:
            keyword = keyword.strip()
            logger.info("Search for: " + keyword)
            stock_df_new = extractor.get_assets_by_keywords([keyword], params)
            stock_df_new = prepare_df(stock_df_new)
            stock_dfs.append(stock_df_new)
        stock_df = pd.concat(stock_dfs).reset_index(drop=True)
        stock_df = filter_stock_results(stock_df, affinity_descriptions[affinity], n=params['limit'])
        results_dict[affinity] = stock_df
        logger.info(f"Returning top {params['limit']} results for affinity {affinity}: {stock_df}")

    return results_dict


def get_licensed_footages_per_affinity(affinity_descriptions: Dict[str, str], user, content_type: int) -> Dict[str, pd.DataFrame]:
    """Match licensed footages to the given affinities.

    Calculate relevance score between each licensed footage and the selected affinities.
    Match each footage to the best affinity.

    Args:
        affinity_descriptions: Dictionary with a description for each affinity.
        user: User giving the request.
        content_type: 1 (videos) or 2 (images).

    Returns:
        Dictionary with a results dataframe for each affinity (fields: 'id', 'title', 'score').

    """
    footages_df = pd.DataFrame(list(get_licensed_footages(user=user, content_type=content_type).all().values('id', 'title')))
    logger.info(f"Found {len(footages_df)} licensed footages")
    description_is_empty = footages_df.title == ''
    if any(description_is_empty):
        logger.info(f"Footages with empty descriptions found. They will be rated with relevance_score=0. "
                    f"{footages_df[description_is_empty]}.")
        footages_df.loc[description_is_empty, 'title'] = 'WallE temp description'

    affinities = list(affinity_descriptions.keys())
    if len(footages_df) == 0:
        df = pd.DataFrame(columns=['id', 'title', 'score'])
        return {affinity_name: df for affinity_name in affinities}
    processing_pipeline = PipelineFactory()(PipelineType.TEXT_PROCESSING)
    affinity_descriptions = list(affinity_descriptions.values())
    logger.info(f"affinity_descriptions: {affinity_descriptions}.")
    sim_scores = []
    for affinity_description in affinity_descriptions:
        sim_scores.append(processing_pipeline(affinity_description, footages_df.title))
    sim_scores = np.array(sim_scores)
    sim_scores[:, description_is_empty] = 0
    best_affinity_ids = np.argmax(sim_scores, axis=0)
    footages_df['score'] = np.max(sim_scores, axis=0)
    results_dict = {}
    for i, affinity_name in enumerate(affinities):
        results_dict[affinity_name] = footages_df.loc[best_affinity_ids == i]
    logger.info(f"Licensed footages matched: {results_dict}.")
    return results_dict


def extract_user_params(obj) -> Dict:
    """Extract information from Query model to a dictionary with search parameters.

    Args:
        obj: Query object.

    Returns:
        Dictionary with search parameters.

    """
    def extract_content_type(choice):
        """Translate integer choice to lowercase name of content type.
        """
        return dict(ContentTypeChoices.choices)[choice].lower()

    params = dict()
    params['content_type'] = extract_content_type(obj.content_type)
    params['limit'] = obj.limit

    params_any = [obj.orientation, obj.gender, obj.ethnicity, obj.age, obj.number]
    params_names_any = ["orientation", "people_gender", "people_ethnicity", "people_age", "people_number"]
    for param_value, param_name in zip(params_any, params_names_any):
        if param_value != 'any':
            params[param_name] = param_value
    logger.info(f"Extracted params: {params}")
    return params


def find_and_create_footages(stock_providers, user_params, query_id, user_request_id, storage):
    keywords_per_affinity = prepare_affinity_keywords_mapping(user_request_id)
    logger.info(f"Query with keywords: {keywords_per_affinity}")
    affinity_descriptions = prepare_affinity_descriptions(user_request_id)
    for stock_provider in stock_providers:
        footages_per_affinity = get_footages_per_affinity(keywords_per_affinity, affinity_descriptions,
                                                          stock_provider, user_params)
        create_footage_db_entries(footages_per_affinity, user_request_id, query_id, stock_provider)
    add_color_similarity_score(user_request_id, query_id, storage=storage, use_keda=True)
    add_total_score(user_request_id)


def match_and_create_licensed_footages(request, user_request_id, content_type, storage):
    affinity_descriptions = prepare_affinity_descriptions(user_request_id)
    footages_per_affinity = get_licensed_footages_per_affinity(affinity_descriptions, request.user, content_type)
    create_footage_db_entries(footages_per_affinity, user_request_id, query_id=None, stock_provider=None)
    add_color_similarity_score(user_request_id, query_id=None, storage=storage, use_keda=True)
    add_total_score(user_request_id)
