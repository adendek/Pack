import json
from typing import Dict, List
import requests
from pathlib import Path
import asyncio
import ssl
from io import BytesIO
from urllib.error import URLError
from urllib.request import urlopen
from loguru import logger


def str_to_dict(dict_as_string: str) -> Dict[str, str]:
    """
    Convert query parameters into dictionary.
    """
    json_acceptable_string = dict_as_string.replace("'", "\"")
    return json.loads(json_acceptable_string)


def download_file(url: str, path: str) -> None:
    """Download file (e.g. mp4, png).

    Args:
        url: URL to download from.
        path: File name for saving.

    """
    response = requests.get(url)
    if response.status_code != 200:
        raise RuntimeError(f"Request to URL: {url} returned {response.status_code}.")

    with open(path, "wb") as f:
        f.write(response.content)


def create_media_file_structure():
    Path("media/footages").mkdir(parents=True, exist_ok=True)
    Path("media/templates").mkdir(parents=True, exist_ok=True)
    Path("media/video_ads").mkdir(parents=True, exist_ok=True)


async def gather_async_tasks(tasks: List):
    coroutine = await asyncio.gather(*[asyncio.create_task(task) for task in tasks])
    return coroutine


async def async_download_video(url: str, save_path: str) -> str:
    """Download a single video from a specified URL.

   Args:
        url: str that represents a video URL.
        save_path: destination path for the video.

    Returns:
        Local path of the downloaded video.
    """
    logger.info(f"Downloading video from url {url} ")
    ssl_context = ssl.create_default_context()
    ssl_context.check_hostname = False
    ssl_context.verify_mode = ssl.CERT_NONE
    try:
        download_response = urlopen(url, context=ssl_context)
        logger.info(f"response {download_response}")
        logger.info(f"saving video into file {save_path}")
        video_data = BytesIO(download_response.read())
        with open(save_path, "wb") as f:
            f.write(video_data.read())
            f.flush()
        logger.info("saving done")
        return save_path

    except URLError as e:
        logger.error(f"Error downloading video {e}")
