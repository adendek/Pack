from django import template
import os
from ..models import ProcessedFootage
from django.core.exceptions import ObjectDoesNotExist

register = template.Library()


@register.filter(name='was_selected', is_safe=True)
def was_selected(value):
    return value.filter(was_selected=True)

@register.filter(name='get_item', is_safe=True)
def get_item(dictionary, key):
    return dictionary.get(key)

@register.filter(name='get_item_str', is_safe=True)
def get_item_str(dictionary, key):
    return dictionary.get(str(key))

@register.filter(name='get_item_i', is_safe=True)
def get_item_i(list_input, i):
    return list_input[i-1]

@register.filter(name='fullname', is_safe=True)
def fullname(letter):
    if letter == 'S':
        return 'Shutterstock'
    elif letter == 'A':
        return 'AdobeStock'
    elif letter == 'M':
        return 'MediaPool'


@register.filter(name='get_affinities', is_safe=True)
def get_affinities(objects, ids):
    return " + ".join([objects.get(pk=pk).affinity.name for pk in ids])


@register.filter(name='get_affinities_from_video', is_safe=True)
def get_affinities_from_video(video):
    return " + ".join([
        f"{footage.affinity.affinity.name} [{footage.affinity.affinity.pk}]"
        for footage in video.footages.all()
    ])


@register.filter(name='missing_to_html_str', is_safe=True)
def missing_to_html_str(missing_files):
    def new_row(row_values, head=False):
        if head:
            start = '<th>'
            end = '</th>'
        else:
            start = '<td>'
            end = '</td>'
        row = '<tr>'
        for value in row_values:
            row += start + str(value) + end
        row += '</tr>'
        return row
    err = '<span style="color:red"> ERROR: </span>'
    if missing_files is True:
        return_str = f'{err} Missing template. Upload the template to proceed.<br>'
    elif not missing_files:
        return_str = ''
    else:
        # substitute for the new upload link when ready
        return_str = f'{err} Some of the footages are missing. ' \
                     '<a href="/upload">Upload the footages</a> ' \
                     'or remove them from the report:<br><br>' \
                     '<table class="table table-bordered">'
        return_str += new_row(['Id', 'Footage id', 'Description', 'Preview'], head=True)
        for processed_footage in missing_files:
            footage = processed_footage.footage
            return_str += new_row([processed_footage.id, footage.id, footage.title, f'<a href={footage.url}>URL</a>'])
        return_str += '</table>'
    return return_str


@register.filter(name='ready_to_assemble', is_safe=True)
def ready_to_assemble(video, storage_files=None):
    for processed_footage in video.footages.all():
        if not processed_footage.footage.purchased:
            return False
        if storage_files and processed_footage.footage.path not in storage_files:
            return False
    if storage_files and video.template.path not in storage_files:
        return False
    elif not os.path.exists(video.template.path):
        return False
    return True


@register.filter(name='any_ready_to_assemble', is_safe=True)
def any_ready_to_assemble(user_request, storage_files=None):
    for video in user_request.video_set.all().filter(was_selected=True):
        if ready_to_assemble(video, storage_files):
            return True
    return False


@register.filter(name='missing_videos', is_safe=True)
def missing_videos(video, storage_files=None):
    missing = []
    for processed_footage in video.footages.all():
        if not processed_footage.footage.purchased:
            missing.append(str(processed_footage.footage.id))
        elif storage_files and processed_footage.footage.path not in storage_files:
            missing.append(str(processed_footage.footage.id))
    if storage_files and video.template.path not in storage_files:
        missing.append('ad template')
    elif not os.path.exists(video.template.path):
        missing.append('ad template')
    return ', '.join(missing)

@register.filter(name='get_footages', is_safe=True)
def get_footages(ids):
    footages = []
    for i in ids:
        try:
            footages.append(ProcessedFootage.objects.get(id=i))
        except ObjectDoesNotExist:
            continue
    return footages

