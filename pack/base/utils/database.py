import os.path
from functools import partial
from typing import Dict, List
import pandas as pd
from loguru import logger
from ..models import UserRequest, ProcessedAffinity, Footage, ProcessedFootage, Query, Video, ContentSourceChoices, User
import numpy as np


def get_licensed_footages(user: User = None, content_type: int = 1) -> List[Footage]:
    """Select licensed footages from the database.

    Args:
        user: User that asks for the licensed footages.
        content_type: 1 (videos) or 2 (images).

    Returns:
        List of Footage objects with purchased=True available for the user.
    """
    logger.info("Getting licensed footages")
    licensed_footages = Footage.objects.filter(purchased=True).filter(reusable=True)
    if user:
        user_footages = Footage.objects.filter(purchased=True).filter(reusable=False).filter(added_by=user)
        licensed_footages = licensed_footages | user_footages
    return licensed_footages.filter(content_type=content_type)



def mark_affinities_as_selected(affinities: List[ProcessedAffinity], request) -> List[int]:
    """Set the 'was_selected' flag of ProcessedAffinity to True / False based on the request.
    """
    return mark_objects_as_selected(affinities, request, prefix="selected_affinity_")


def add_footages_to_cart(footages: List[ProcessedFootage], request) -> List[int]:
    """Set the 'was_selected' flag of ProcessedFootages to True based on the request.

    This funtion only adds the selected footages. It does not remove the footages
    selected in the past and not selected in the current request.

    Args:
        footages: List of footages shown to the user.
        request: Django HttpRequest object with selected footages.

    Returns:
        IDs of selected footages.

    """
    selected_footages = []
    for footage in footages:
        is_selected = request.POST.get(f"selected_footage_{footage.id}")
        if is_selected:
            footage.was_selected = True
            logger.info(f"Changing value {footage.id},{footage.was_selected} ")
            footage.save()
            selected_footages.append(footage.id)
    return selected_footages


def update_footage_selection(footages: List[ProcessedFootage], request) -> List[int]:
    """
    Set the 'was_selected' flag of ProcessedFootages to True / False based on the request.
    """
    return mark_objects_as_selected(footages, request, prefix="selected_footage_")


def mark_videos_as_selected(videos: List[Video], request) -> List[int]:
    """
    Set the 'was_selected' flag of Videos to True / False based on the request.
    """
    return mark_objects_as_selected(videos, request, prefix="selected_video_")


def mark_objects_as_selected(objects: List, request, prefix: str) -> List[int]:
    """Set the 'was_selected' flag of the objects to True / False based on the request.

    Args:
        objects: List of objects displayed to the user.
        request: Django HttpRequest object with selected objects.
        prefix: Name prefix of the checkbox elements in HTML.

    Returns:
        IDs of the selected objects.

    """
    selected_objects = []
    for obj in objects:
        is_selected = request.POST.get(f"{prefix}{obj.id}")
        if is_selected:
            if not obj.was_selected:
                obj.was_selected = True
                logger.info(f"Changing value {obj.id},{obj.was_selected} ")
                obj.save()
            selected_objects.append(obj.id)
        elif obj.was_selected:
            obj.was_selected = False
            logger.info(f"Changing value {obj.id},{obj.was_selected} ")
            obj.save()
    return selected_objects


def generate_new_id(ids):
    """Return first available ID.

    Args:
        ids: Sorted list of integer IDs.

    Returns:
        smallest positive integer that is not in ids

    """
    if not ids:
        return 1
    ids = sorted(ids)
    if ids[0] > 1:
        return 1
    for i in range(len(ids)):
        try:
            if ids[i+1] - ids[i] > 1: break
        except IndexError:
            break
    return ids[i] + 1
