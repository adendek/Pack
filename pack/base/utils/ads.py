from typing import Dict, List, Tuple, NamedTuple, Any
from django.core import mail
from datetime import datetime
import pandas as pd
from loguru import logger
from stockbot import PipelineFactory, PipelineType
import os
import yaml
import moviepy.editor as mpy
from ..models import Footage, ProcessedFootage, Video, AdsQuery
import ast
from .generic_utils import async_download_video, gather_async_tasks
from .assets_processing import Slot
from .azure_utils import BlobStorage
import asyncio

class AdsCreationConfig(NamedTuple):
    slots: List[Slot]
    size: Tuple[float, float]
    clip: List[float]
    speed: List[float]

    def to_dict(self) -> dict[str, Any]:
        return {'slots': [tuple(slot) for slot in self.slots],
                'size': self.size,
                'clip': self.clip,
                'speed': self.speed}


def create_ad(
        template_path: str, footages: List[ProcessedFootage], ads_query: AdsQuery,
        save_dir: str = 'media/footages', size: Tuple[int, int] = None, storage: BlobStorage = None,
) -> mpy.CompositeVideoClip:
    """Assemble an ad using specified template, stock footages and ads_query.

    Args:
        template_path: Path to video template file.
        footages: List of ProcessedFootage objects for ad creation.
        ads_query: AdsQuery object.
        save_dir: Directory for saving tmp footage files.
        size: Ad size as a tuple (width, height). If None, set to (ads_query.width, ads_query.height).
        storage: Object of class BlobStorage.

    Returns:
        Created video ad.

    """
    if not size:
        size = (ads_query.width, ads_query.height)
    config = AdsCreationConfig(ads_query.slots, size,
                               [footage.start_time for footage in footages],
                               [footage.speed for footage in footages])
    download_tasks = []
    if not os.path.exists(template_path) and storage is not None:  # download template from blob storage
        url = storage.generate_sas_url(template_path)
        download_tasks.append(async_download_video(url=url, save_path=template_path))

    if any([footage.footage.purchased for footage in footages]):
        logger.info("Licensed footage detected, using local footage files.")
        urls = {}
        paths = {}
        for processed_footage in set(footages):
            footage = processed_footage.footage
            if not footage.purchased:
                urls[processed_footage.pk] = footage.url
                paths[processed_footage.pk] = os.path.join(save_dir, os.path.split(footage.url)[1])
            elif storage is not None:
                urls[processed_footage.pk] = storage.generate_sas_url(footage.path)
                paths[processed_footage.pk] = footage.path
                if not urls[processed_footage.pk]:   # footage not found in storage
                    urls[processed_footage.pk] = footage.url
                    paths[processed_footage.pk] = os.path.join(save_dir, os.path.split(footage.url)[1])
            else:
                if os.path.exists(footage.path):
                    paths[processed_footage.pk] = footage.path
                else:
                    raise FileNotFoundError(f'Footage {footage.path} not found locally. Provide this file, '
                                            f'set purchased=False for Footage object ({footage.pk}) '
                                            f'or enable Azure Blob Storage access.')
        for footage_id, url in urls.items():
            download_tasks.append(async_download_video(url=url, save_path=paths[footage_id]))

        asyncio.run(gather_async_tasks(download_tasks))
        ad = _create_ad(template_path, [paths[footage.pk] for footage in footages], config, local_paths=True)
        for path in paths.values():
            logger.info(f"Removing temporary file: {path}")
            os.remove(path)
        return ad
    else:
        asyncio.run(gather_async_tasks(download_tasks))
        return _create_ad(template_path, [footage.footage.url for footage in footages], config, local_paths=False)


def _create_ad(
        template_path: str, stock_paths: List, config: AdsCreationConfig, local_paths: bool = False
) -> mpy.CompositeVideoClip:
    """Assemble an ad using specified template, stock footages and a config.

    Args:
        template_path: Path to video template file.
        stock_paths: List of paths to video template file.
        config: AdsCreationConfig object.
        local_paths: If True, search for stock paths locally, else treat them as URLs.

    Returns:
        Created video ad.

    """
    logger.info(f"Creating ad with template {template_path.split('/')[-1]}.")
    logger.info(f"Using config: {config}.")
    logger.info("Saving config file.")
    config_path = f"tmp_config{datetime.now().strftime('%Y%m%d-%H%M%S')}.yaml"
    with open(config_path, "w") as file:
        yaml.dump(config.to_dict(), file)
    if local_paths:
        logger.info("Using local footage files.")
        processing_pipeline = PipelineFactory(
            config_path=config_path
        )(PipelineType.VIDEO_PROCESSING)
        video = processing_pipeline(video_paths=stock_paths, template_path=template_path, mask_path=None)
    else:
        logger.info("Fetching footage files from URLs.")
        processing_pipeline = PipelineFactory(
            config_path=config_path
        )(PipelineType.VIDEO_PROCESSING_FROM_URLS)
        video = processing_pipeline(video_urls=stock_paths, template_path=template_path, mask_path=None)
    os.remove(config_path)
    return video


def recreate_ad(video: Video, use_template_size=False, storage: BlobStorage = None) -> mpy.CompositeVideoClip:
    """Assemble an ad using a Video object.

    Useful when an ad was created in the past, but its file was already deleted.

    Args:
        video: Object from Video model.
        use_template_size: If True, set ad size to template size, else use AdsQuery size.
        storage: Object of class BlobStorage.

    Returns:
        Created video ad.

    """
    logger.info(f"Recreating Video id={video.pk}.")
    template = video.template
    ads_query = video.ads_query
    footages = [ProcessedFootage.objects.get(pk=footage_id) for footage_id in video.footage_order]
    if use_template_size:
        size = (template.width, template.height)
    else:
        size = (ads_query.width, ads_query.height)

    return create_ad(template.path, footages, ads_query, size=size, storage=storage)


def send_report_email(dest_address: str):
    """Compose and send report email.
    """

    def build_email_body():
        """Extracts all relevant information about selected ads.

        TODO: implement this method
        """
        body = f"In the future this email will contain all information about selected footages and how to buy them. \n" \
               f"Right now it is just a placeholder"\
                f"Message sent {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}"

        return body

    def build_subject():
        return "WallE: Hyper personalizing marketing using AI. Summary!   "

    with mail.get_connection() as connection:
        mail.EmailMessage(
            build_subject(),
            build_email_body(),
            "walle-no-reply@bayer.com",
            [dest_address],
            connection=connection
        ).send()


def generate_excel_report(videos: List[Video]) -> str:
    """Build a report describing selected videos and save it to Excel file.

    Args:
        videos: List of videos to report.

    Returns:
        Filename of the saved report, including timestamp.

    """

    def generate_file_name() -> str:
        user_request = videos[0].ads_query.user_request
        return f"report_{user_request.pk}_{datetime.now().strftime('%Y%m%d-%H%M%S')}.xlsx"

    def build_template_df() -> pd.DataFrame:
        template = videos[0].template
        ads_query = videos[0].ads_query
        template_df = pd.DataFrame(index=['id', 'slots', 'file name', 'width', 'height'])
        template_df['value'] = [str(template.pk), ads_query.slots, template.path, template.width, template.height]
        return template_df

    def build_videos_df() -> pd.DataFrame:
        ads_query = videos[0].ads_query
        slots_content = [[] for _ in ads_query.slots]
        ids = []
        for video in videos:
            ids.append(str(video.pk))
            for i, footage_id in enumerate(video.footage_order):
                slots_content[i].append(footage_id)
        videos_df = pd.DataFrame({'id': ids})
        for i in range(len(ads_query.slots)):
            videos_df[f'slot_{i + 1}'] = slots_content[i]
        return videos_df

    def build_footage_dfs() -> Tuple[pd.DataFrame, pd.DataFrame]:
        urls = []
        descriptions = []
        ids = []
        orig_ids = []
        start_times = []
        speeds = []
        user_urls = []
        for video in videos:
            for processed_footage in video.footages.all():
                footage = processed_footage.footage
                urls.append(footage.url)
                descriptions.append(footage.title)
                ids.append(str(processed_footage.id))
                orig_ids.append(str(footage.id))
                start_times.append(processed_footage.start_time)
                speeds.append(processed_footage.speed)
                if footage.source == 2:  # shutterstock
                    user_urls.append(f'https://shutterstock.com/video/clip-{footage.id}')
                else:
                    user_urls.append('')
        footage_df = pd.DataFrame({'id': ids, 'footage_id': orig_ids, 'description': descriptions, 'url': urls,
                                   'start_time': start_times, 'speed': speeds})
        footage_df = footage_df.drop_duplicates()

        purchased_footages = [str(footage.id) for footage in Footage.objects.filter(purchased=True)]
        user_footage_df = pd.DataFrame({'footage_id': orig_ids, 'description': descriptions, 'url': user_urls})
        user_footage_df = user_footage_df[~user_footage_df.footage_id.isin(purchased_footages)]
        user_footage_df = user_footage_df.drop_duplicates()
        return footage_df, user_footage_df


    logger.info(f"Building excel report for {len(videos)} videos: {[video.pk for video in videos]}.")

    videos_df = build_videos_df()
    logger.info(f"videos_df: {videos_df}")

    template_df = build_template_df()
    logger.info(f"template_df: {template_df}")

    footage_df, user_footage_df = build_footage_dfs()
    logger.info(f"footage_df: {footage_df}")
    logger.info(f"user_footage_df: {user_footage_df}")

    file_name = generate_file_name()
    logger.info(f"All dataframes ready. Saving report to {file_name}.")
    with pd.ExcelWriter(file_name) as writer:
        user_footage_df.to_excel(writer, sheet_name='footages to buy')
        videos_df.to_excel(writer, sheet_name='videos')
        template_df.to_excel(writer, sheet_name='template')
        footage_df.to_excel(writer, sheet_name='footages')
    logger.info("Report saved.")
    return file_name


class ReportParser:
    def __init__(self, report_path):
        self.report_path = report_path
        self.template_df = pd.read_excel(report_path, sheet_name='template', index_col=0)
        self.videos_df = pd.read_excel(report_path, sheet_name='videos', index_col=1)
        self.footage_df = pd.read_excel(report_path, sheet_name='footages', index_col=1)
        self.template_path = self.template_df.loc['file name', 'value']

    def get_slot_columns(self) -> List[str]:
        return self.videos_df.columns[self.videos_df.columns.str.startswith('slot')]

    def get_processed_footages(self) -> List[ProcessedFootage]:
        slot_columns = self.get_slot_columns()
        processed_footages = [list(self.videos_df[slot_column]) for slot_column in slot_columns]
        processed_footages = set(sum(processed_footages, []))
        return [ProcessedFootage.objects.get(id=pf_id) for pf_id in processed_footages]

    def get_videos_dict(self) -> Dict[str, List[str]]:
        slot_columns = self.get_slot_columns()
        videos_dict = {}
        for i in self.videos_df.index:
            videos_dict[i] = list(self.videos_df.loc[i, slot_columns])
        return videos_dict

    def get_slots(self) -> List[Slot]:
        slots = ast.literal_eval(self.template_df.loc['slots', 'value'])
        return [Slot(slot[0], slot[1]) for slot in slots]

    def get_size(self) -> Tuple[int, int]:
        return self.template_df.loc['width', 'value'], self.template_df.loc['height', 'value']

    def get_footage_id(self, processed_footage_id) -> str:
        return self.footage_df.loc[processed_footage_id, 'footage_id']

    def get_start_time(self, processed_footage_id):
        return float(self.footage_df.loc[processed_footage_id, 'start_time'])

    def get_speed(self, processed_footage_id):
        return float(self.footage_df.loc[processed_footage_id, 'speed'])


def find_missing_report_files(report_path: str, storage: BlobStorage = None) -> Dict[str, Any]:
    """Go through the report and check which files are missing to create all the ads.

    Args:
        report_path: Path to the generated report.
        storage: Object of class BlobStorage.

    Returns:
        Dictionary with the following fields:
         - 'missing_footages': list of processed footages that are missing and need to be licensed
         - 'template_missing': True if the template file doesn't exist
         - 'template_path': local path to the template file.

    """
    logger.info("Finding missing footages.")
    report = ReportParser(report_path)
    missing_footages = []
    for processed_footage in report.get_processed_footages():
        footage = processed_footage.footage
        footage_exists = os.path.exists(footage.path)
        if storage is not None and storage.contains(footage.path):
            footage_exists = True
        if footage.path is None or not footage_exists or not footage.purchased:
            missing_footages.append(processed_footage)
    logger.info(f"Missing footages: {missing_footages}")

    if storage is not None and not os.path.exists(report.template_path):
        logger.info(f"Downloading template from blob storage to file {report.template_path}.")
        storage.download_blob(file_name=report.template_path, save_path=report.template_path)
    logger.info(f"Template {report.template_path} found: {os.path.exists(report.template_path)}")

    return {'missing_footages': missing_footages,
            'template_missing': not os.path.exists(report.template_path),
            'template_path': report.template_path}


def create_ads_from_report(report_path: str, storage: BlobStorage = None) -> Dict[str, mpy.CompositeVideoClip]:
    """Create video ads based on the genereted report.

    Args:
        report_path: Path to the generated report.
        storage: Object of class BlobStorage.

    Returns:
        Dictionary with ad IDs as keys and video ads as values.

    """
    report = ReportParser(report_path)
    videos_dict = report.get_videos_dict()
    video_ads = {}
    logger.info(f"Generating {len(videos_dict)} video ads.")
    download_tasks = []
    if storage is not None and not os.path.exists(report.template_path):
        logger.info(f"Downloading template from blob storage to file {report.template_path}.")
        url = storage.generate_sas_url(report.template_path)
        download_tasks.append(async_download_video(url=url, save_path=report.template_path))

    for video_id in videos_dict:
        logger.info(f"Generating video with id={video_id}.")
        f_paths = []
        starts = []
        speeds = []
        for pf_id in videos_dict[video_id]:
            footage_id = report.get_footage_id(pf_id)
            footage = Footage.objects.get(id=footage_id)
            if footage.path is None:
                raise FileNotFoundError(f"File for footage {footage_id} does not exist!")
            else:
                if not os.path.exists(footage.path) and storage is not None:  # download from blob storage to local
                    logger.info(f"Downloading footage {footage.id} from blob storage to file {footage.path}.")
                    url = storage.generate_sas_url(footage.path)
                    download_tasks.append(async_download_video(url=url, save_path=footage.path))
                f_paths.append(footage.path)
            starts.append(report.get_start_time(pf_id))
            speeds.append(report.get_speed(pf_id))
        config = AdsCreationConfig(report.get_slots(), report.get_size(), starts, speeds)
        video_ad = _create_ad(report.template_path, f_paths, config=config, local_paths=True)
        video_ads[video_id] = video_ad
    return video_ads
