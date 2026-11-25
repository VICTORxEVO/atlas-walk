"""
{% asset 'js/main.js' %}  ->  /static/js/main.js?v=1732540000

Why? Browsers keep a copy of CSS/JS files ("cache") to load pages faster.
When we change a file, the browser may keep using the OLD copy, and the
page breaks in strange ways (buttons stuck on "Adding…").

Adding ?v=<time the file was last changed> gives every new version a new
address, so the browser is forced to download it again. This is called
"cache busting".
"""
import os

from django import template
from django.contrib.staticfiles import finders
from django.templatetags.static import static

register = template.Library()


@register.simple_tag
def asset(path):
    url = static(path)
    file_path = finders.find(path)  # the real file on disk
    if file_path:
        version = int(os.path.getmtime(file_path))
        return f'{url}?v={version}'
    return url
