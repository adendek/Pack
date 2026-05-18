import numpy as np
import itertools
from loguru import logger
from typing import Dict, List, Tuple
from ..models import UserRequest, ProcessedAffinity, AffinityKeyword, Affinity
from stockbot import PipelineFactory, PipelineType


def prepare_affinity_keywords_mapping(user_request_id: int) -> Dict[str, List[str]]:
    """Return a dictionary of keywords for each selected affinity.

    Extract all selected affinities for a given session,
    then extract associated keywords to those affinities.

    Args:
        user_request_id: UserRequest ID of the current session.

    Returns:
        Dictionary with affinity names as keys and keywords lists as values.

    """
    user_request = UserRequest.objects.get(pk=user_request_id)
    affinities = ProcessedAffinity.objects.filter(user_request=user_request).filter(was_selected=True)
    logger.info(f"Preparing affinity-keywords mapping for {len(affinities)} affinities.")
    affinity_keywords_mapping = {
        affinity.affinity.name:
            ([keyword.name for keyword in AffinityKeyword.objects.filter(affinity=affinity.affinity)])
        for affinity in affinities
    }
    logger.info(f"Affinity-keywords mapping ready: {affinity_keywords_mapping}.")
    return affinity_keywords_mapping


def prepare_affinity_descriptions(user_request_id: int) -> Dict[str, str]:
    """Return a dictionary that contains a description for each selected affinity.

    Args:
        user_request_id: UserRequest ID of the current session.

    Returns:
        Dictionary with affinity names as keys and affinity descriptions as values.

    """
    user_request = UserRequest.objects.get(pk=user_request_id)
    affinities = ProcessedAffinity.objects.filter(user_request=user_request).filter(was_selected=True)
    logger.info(f"Preparing affinity descriptions for {len(affinities)} affinities.")
    affinity_descriptions = {
        affinity.affinity.name: affinity.affinity.description for affinity in affinities
    }
    logger.info(f"Affinity descriptions ready: {affinity_descriptions}.")
    return affinity_descriptions


def match_affinities(campaign_description: str):
    """Get similarity scores between campaign description and each affinity.

    Args:
        campaign_description: Target audience description.

    Returns:
        Python zip object that produces tuples (affinity_id, score).

    """
    logger.info(f"Processing campaign: {campaign_description}")

    def match_affinity(affinities):
        processing_pipeline = PipelineFactory()(PipelineType.TEXT_PROCESSING)
        return processing_pipeline(campaign_description, affinities)

    affinities = Affinity.objects.all()
    affinities_as_str = [affinity.name for affinity in affinities]
    logger.info(f"All affinities to be matched: {affinities_as_str}")
    return zip([affinity.id for affinity in affinities],
               match_affinity(affinities_as_str))


def get_priority_based_on_score(score: float) -> int:
    """Get priority based on score in [0, 1].

    High score results in the highest priority (1).

    """
    ranges = [0.1, 0.3, 0.5, 0.8]
    max_priority = len(ranges) + 1
    priority = max_priority - np.searchsorted(ranges, score)
    logger.info(f"Calculating priority for score={score}: priority={priority}.")
    return priority


def calc_nmax(affinities: List[ProcessedAffinity], nslots: int) -> Dict[str, int | Dict]:
    """Calculate minimum, default and maximum values of nmax.

    nmax = allowed number of repetitions for each affinity in an ad.

    Args:
        affinities: Selected affinities.
        nslots: Number of slots in the template.

    Returns:
        Dictionary with fields:
         - 'min_nmax': minimum nmax (int, common for all affinities)
         - 'nmax': default values of nmax (dictionary)
         - 'max_nmax': maximum values of nmax (dictionary).

    """
    min_nmax = 0 if len(affinities) > 1 else nslots
    max_nmax = {
        affinity.pk: min(nslots, len(affinity.processedfootage_set.all().filter(was_selected=True)))
        for affinity in affinities
    }

    nmax_default = int(np.ceil(nslots / len(affinities)))
    nmax = {str(affinity.pk): min(nmax_default, max_nmax[affinity.pk]) for affinity in affinities}

    return {'min_nmax': min_nmax, 'nmax': nmax, 'max_nmax': max_nmax}


def get_combinations(affs_nmax: Dict[int, int], nslots: int) -> List[Tuple[int, ...]]:
    """Get all possible affinity combinations for ad assembly.

    Args:
        affs_nmax: Dictionary with allowed number of repetitions for each affinity ID.
        nslots: Number of slots in the ad template.

    Returns:
        List of possible combinations, sorted by their diversity
         - most diverse combinations, i.e. containing the fewest repetitions, go first
         - each combination is a tuple of length = nslots containing affinity IDs.

    """
    full_aff_list = []
    for aff_id, k in affs_nmax.items():
        full_aff_list += [int(aff_id)] * min(int(k), nslots)
    results = []
    for combination in itertools.combinations(full_aff_list, nslots):
        if combination not in results:
            logger.info(f"Found new combination: {combination}.")
            results.append(combination)
    return sorted(results, key=lambda a_list: len(set(a_list)), reverse=True)
