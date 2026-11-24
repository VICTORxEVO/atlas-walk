"""
A context processor adds variables to EVERY template automatically.
Here: the list of categories, used by the header menu and the footer.
"""
from .models import Category


def navigation(request):
    return {'nav_categories': Category.objects.all()}
