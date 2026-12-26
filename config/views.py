"""Views that belong to the whole site, not to one app."""
from django.utils.translation import get_language_from_path, override
from django.views.i18n import set_language as django_set_language


def set_language(request):
    """
    The EN / FR / AR buttons.

    To translate the page's address (/en/shop/ -> /fr/shop/), Django must first
    recognize it, and it only recognizes addresses in the CURRENT language.
    This view has no language in its own address, so Django would guess from
    the cookie or the browser, which can differ from the page the visitor is
    on (e.g. after pressing Back). So we use the language of that page.
    """
    page_language = get_language_from_path(request.POST.get('next', ''))
    if page_language is None:
        return django_set_language(request)
    with override(page_language):
        return django_set_language(request)
