from django import template
from django.db import DatabaseError

from ..models.videos import Video, sources_for

register = template.Library()


@register.simple_tag
def site_video(key):
    """The Meet GSSL or Solar MRV video's files: {% site_video "meet-gssl" as video %}."""
    try:
        video = Video.objects.filter(key=key).first()
    except DatabaseError:
        video = None
    data = sources_for(key, video)
    data["title"] = video.title if video else dict(Video.KEY_CHOICES)[key]
    return data
