import re

from django import template
from django.utils.html import strip_tags

register = template.Library()


@register.filter
def label_text(value):
    """Keep words separated where legacy headings used HTML line breaks."""
    return strip_tags(re.sub(r'<br\s*/?>', ' ', str(value), flags=re.IGNORECASE))
