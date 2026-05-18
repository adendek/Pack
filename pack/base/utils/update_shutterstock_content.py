from furl import furl
from typing import Dict, List, NamedTuple, Tuple
import json
import requests
import os
from loguru import logger
import re
from django.core.files.storage import default_storage
from ..models import Footage
from .footages import prepare_df
from stockbot import ShutterstockContentExtractor, Config
import numpy as np
from pathlib import Path
from PIL import Image
from .assets_processing import get_first_frame, get_first_frame_from_url
from .generic_utils import download_file
from .azure_utils import BlobStorage


MaybeFootageWithPath = Tuple[Footage, str, str] | bool
def upload_shutterstock_video(
        f, threshold=0.1, save_dir: str = 'media/footages/'
) -> MaybeFootageWithPath:
    """Upload video manually and search for a matching footage object.

    Args:
        f: Video file in a Django class UploadedFile.
        threshold: If distance < threshold, frames are considered a match.
        save_dir: Path for saving the videos.

    Returns:
        Footage object matching the uploaded video and path to the uploaded video
        or False if no matching footage was found.

    """
    def extract_numbers_from_name(input_string):
        pattern = r'\d+'
        return re.findall(pattern, input_string)

    extractor = ShutterstockContentExtractor(Config("base/configs/shutterstock_extraction.yml"))

    full_path = default_storage.save(os.path.join(save_dir, f.name), f)
    frame1 = get_first_frame(full_path)

    candidate_ids = set(extract_numbers_from_name(f.name))
    candidate_ids = [i for i in candidate_ids if len(i) > 4]
    logger.info(f"Searching for a match for video: {f.name}.")
    footage_distances = get_candidate_distances(candidate_ids, extractor, frame1)
    if not footage_distances:
        logger.info("No Shutterstock candidates found.")
        logger.info(f"Removing file {full_path}")
        os.remove(full_path)
        return False

    best_match_id = min(footage_distances, key=footage_distances.get)
    if footage_distances[best_match_id] < threshold:
        logger.info(f"Footage {best_match_id} accepted as a match.")
        footage = Footage.objects.get(id=best_match_id)
        file_extension = Path(footage.thumbnail).suffix
        save_path_prefix = os.path.splitext(full_path)[0]
        thumbnail_path = save_path_prefix + '_thumbnail' + file_extension
        logger.info(f"Downloading footage thumbnail from url {footage.thumbnail} to file {thumbnail_path}.")
        download_file(footage.thumbnail, thumbnail_path)
        return footage, full_path, thumbnail_path
    else:
        logger.info("No Shutterstock candidates are within the threshold.")
        logger.info(f"Removing file {full_path}")
        os.remove(full_path)
        return False


def get_candidate_distances(candidate_ids, extractor, frame1: np.ndarray) -> Dict[int, float]:
    """Get distances between first frame from the uploaded video and the candidate footages.

    Args:
        candidate_ids: Iterable with candidate footage IDs.
        extractor: ContentExtractor object.
        frame1: First frame of the uploaded video.

    Returns:
        Dictionary with distance for every footage ID.

    """
    visited_footage_distances = {}
    for video_id in candidate_ids:
        try:
            footage = new_footage(video_id, extractor)
            frame2 = get_first_frame_from_url(footage.url)
            distance = calc_frame_dist(frame1, frame2)
            logger.info(f"Distance to footage {footage.id}: {distance}")
            visited_footage_distances[footage.id] = distance
        except ConnectionRefusedError:
            logger.error(f"Footage {video_id} not found in the Shutterstock API.")
            continue
    for video_id in candidate_ids:
        for footage in Footage.objects.all():
            if str(footage.id) in video_id and footage.id not in visited_footage_distances:
                if footage.url and footage.source == 2:
                    frame2 = get_first_frame_from_url(footage.url)
                    distance = calc_frame_dist(frame1, frame2)
                    logger.info(f"Distance to footage {footage.id}: {distance}")
                    visited_footage_distances[footage.id] = distance
    return visited_footage_distances


def calc_frame_dist(frame1: np.ndarray, frame2: np.ndarray) -> float:
    """Calculate distance between two images, preceded by matching their sizes.

    Args:
        frame1: First image.
        frame2: Second image.

    Returns:
        Normalized RMSE (RMSE / 255) between the images.

    """
    def resize(array, new_size):
        im = Image.fromarray(array)
        return np.array(im.resize(new_size), dtype='int16')

    frame1 = resize(frame1, (frame2.shape[1], frame2.shape[0]))
    return np.sqrt(np.mean(np.square(frame1 - frame2))) / 255


def update_shutterstock_videos(save_dir: str = 'media/footages/',
                               skip: List[str] = [], storage: BlobStorage = None) -> Dict[str, List[str]]:
    """Update footages in the database, based on downloadable Shutterstock videos.

    Args:
        save_dir: Path for saving the videos.
        skip: Video IDs to skip during the update.
        storage: Object of class BlobStorage.

    Returns:
        Dictionary with video IDs in the following keys:
         - new: IDs of updated videos
         - error_get_asset_by_id: videos that raised ConnectionRefusedError
         - error_downloadable_link: videos for which no downloadable link was found,
           that were not caught by ConnectionRefusedError
         - all: all licensed and downloadable videos found.

    """
    extractor = ShutterstockContentExtractor(Config("base/configs/shutterstock_extraction.yml"))
    results = {'new': [],
               'error_get_asset_by_id': [],
               'error_downloadable_link': [],
               'all': []}

    for video_id, license_id in get_licensed_videos():
        results['all'].append(video_id)
        if video_id in skip:
            logger.info(f"Skipping video {video_id}.")
            continue
        try:
            footage = new_footage(video_id, extractor)
        except ConnectionRefusedError:
            results['error_get_asset_by_id'].append(video_id)
            continue

        footage_downloaded = False
        if footage.purchased and footage.path:
            if storage is None:
                footage_file_exists = os.path.exists(footage.path)
            else:
                footage_file_exists = storage.contains(footage.path)
            if footage_file_exists:
                footage_downloaded = True
                logger.info(f"Shutterstock footage {video_id} is already downloaded.")
        if not footage_downloaded:
            url = get_download_url(license_id)
            if url == '':
                logger.info(f"URL for Shutterstock footage {video_id} is not available.")
                results['error_downloadable_link'].append(video_id)
            else:
                file_path = os.path.join(save_dir, url.split('/')[-1])
                logger.info(f"Downloading Shutterstock footage {video_id} to file {file_path}.")
                download_file(url, file_path)

                file_extension = Path(footage.thumbnail).suffix
                save_path_prefix = os.path.splitext(file_path)[0]
                thumbnail_path = save_path_prefix + '_thumbnail' + file_extension
                logger.info(f"Downloading footage thumbnail from url {footage.thumbnail} to file {thumbnail_path}.")
                download_file(footage.thumbnail, thumbnail_path)
                if storage is not None:
                    storage.move_local_file_to_blob(file_name=file_path, save_path=file_path, overwrite=True)
                    storage.move_local_file_to_blob(file_name=thumbnail_path, save_path=thumbnail_path, overwrite=True)

                logger.info(f"Updating Footage object {video_id}")
                footage.purchased = True
                footage.path = file_path
                footage.thumbnail_path = thumbnail_path
                footage.save()
                results['new'].append(video_id)
    logger.info(f"Update results: {results}")
    return results


def new_footage(video_id, extractor):
    """Create footage in the database if it does not exist.

    Args:
        video_id: Video ID in the database.
        extractor: ContentExtractor object.

    Returns:
        Footage object from the database

    """
    logger.info(f"Getting Footage object with id={video_id}")
    if len(Footage.objects.filter(id=video_id)) > 0:
        return Footage.objects.get(id=video_id)

    logger.info(f"Creating Footage object with id={video_id}")
    video_df = extractor.get_asset_by_id(video_id, {"content_type": "video"})
    video = prepare_df(video_df).iloc[0]
    Footage.objects.create(
        id=video_id,
        title=video['description'],
        thumbnail=video['thumb_url'],
        url=video['preview_url'],
        content_type=1,
        source=2,
    )
    return Footage.objects.get(id=video_id)


class VideoMetadata(NamedTuple):
    video_id: str
    license_id: str


def get_licensed_videos(to_files: bool = False) -> List[VideoMetadata]:
    """Get a list of licensed and downloadable Shutterstock videos.

    Args:
        to_files: Whether to save the results in json files.

    Returns:
        Video ID and license ID for the available stock videos.

    """
    i = 1
    per_page = 20
    n = per_page + 1

    headers = {"Authorization": f"Bearer {os.environ['shutterstock_token']}"}
    search_url = "https://api.shutterstock.com/v2/videos/licenses"
    url = furl(search_url)
    url.args['team_history'] = 'true'
    url.args['download_availability'] = 'downloadable'
    url.args['per_page'] = per_page

    video_ids = []
    while (i-1) * per_page < n:
        url.args['page'] = i
        response = requests.get(url, headers=headers)
        videos = response.json()
        if to_files:
            json_object = json.dumps(videos, indent=4)
            with open(f"licensed_videos{i}.json", "w") as outfile:
                outfile.write(json_object)
        for vid in videos['data']:
            video_ids.append(VideoMetadata(vid['video']['id'], vid['id']))

        if n == per_page + 1:
            n = videos['total_count']
        i += 1
    return video_ids


def get_download_url(license_id: str, size: str = 'hd') -> str:
    """Request and return a download URL for a video.

    Args:
        license_id: License ID for a specific video.
        size: Download file size (web / sd / hd / 4k).

    Returns:
        Download URL or an empty string if the URL was not available.

    """
    url = f'https://api.shutterstock.com/v2/videos/licenses/{license_id}/downloads'
    headers = {"Authorization": f"Bearer {os.environ['shutterstock_token']}",
               'Content-type': 'application/json'}
    response = requests.post(url, headers=headers, json={'size': size})
    if response.status_code == 200:
        url = response.json()['url']
    else:
        url = ''
    return url
