"""
Forms check (validate) what the user sends us.

The filters arrive in the URL, for example:
    /en/shop/?q=tee&size=2&size=3&min_price=100&sort=price

Anyone can type anything in a URL (?min_price=hello), so we NEVER trust
it directly. The form turns the text into clean Python values, and
ignores anything invalid instead of crashing.
"""
from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Color, Size


class ProductFilterForm(forms.Form):
    SORT_CHOICES = [
        ('newest', _('Newest')),
        ('price', _('Price: low to high')),
        ('-price', _('Price: high to low')),
        ('name', _('Name: A to Z')),
        ('rating', _('Top rated')),
    ]

    q = forms.CharField(label=_('Search'), required=False, max_length=100)
    # ModelMultipleChoiceField: the user sends ids, we get real Size objects
    size = forms.ModelMultipleChoiceField(
        label=_('Size'), queryset=Size.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    color = forms.ModelMultipleChoiceField(
        label=_('Color'), queryset=Color.objects.all(), required=False,
        widget=forms.CheckboxSelectMultiple,
    )
    min_price = forms.DecimalField(label=_('Min'), required=False, min_value=0, decimal_places=2)
    max_price = forms.DecimalField(label=_('Max'), required=False, min_value=0, decimal_places=2)
    sort = forms.ChoiceField(label=_('Sort by'), choices=SORT_CHOICES, required=False)

    def clean(self):
        cleaned = super().clean()
        low, high = cleaned.get('min_price'), cleaned.get('max_price')
        # If someone swaps them (min 500, max 100), just swap them back
        if low is not None and high is not None and low > high:
            cleaned['min_price'], cleaned['max_price'] = high, low
        return cleaned

    def active_filters(self):
        """How many filters are in use (for the 'Filters (2)' label)."""
        self.is_valid()  # runs the cleaning; invalid fields are simply left out
        data = self.cleaned_data
        return sum([
            bool(data.get('size')),
            bool(data.get('color')),
            data.get('min_price') is not None,
            data.get('max_price') is not None,
        ])
