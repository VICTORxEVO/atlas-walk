"""
Custom template filters, used in HTML like:   {{ product.price|money }}

{% load store_tags %} must be at the top of a template to use them.
"""
from django import template
from django.utils.formats import number_format
from django.utils.translation import gettext as _

register = template.Library()


@register.filter
def money(value):
    """249 -> '249.00 MAD' (and '249,00 MAD' in French, 'درهم' in Arabic)."""
    if value is None or value == '':
        return ''
    # number_format uses the current language's decimal separator
    amount = number_format(value, decimal_pos=2, use_l10n=True, force_grouping=True)
    return f'{amount} {_("MAD")}'
