import re

from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Order

# Cities suggested while typing (the customer can still type any city)
MOROCCAN_CITIES = [
    'Casablanca', 'Rabat', 'Marrakech', 'Fès', 'Tanger', 'Agadir', 'Meknès', 'Oujda',
    'Kénitra', 'Tétouan', 'Salé', 'Essaouira', 'El Jadida', 'Ifrane', 'Ouarzazate', 'Chefchaouen',
]


class CheckoutForm(forms.ModelForm):
    class Meta:
        model = Order
        fields = ['full_name', 'phone', 'address', 'city', 'postal_code']
        labels = {'postal_code': _('Postal code (optional)')}
        widgets = {
            # autocomplete=... lets the browser fill in saved addresses
            'full_name': forms.TextInput(attrs={'autocomplete': 'name'}),
            'phone': forms.TextInput(attrs={'autocomplete': 'tel', 'inputmode': 'tel', 'placeholder': '06 12 34 56 78'}),
            'address': forms.TextInput(attrs={'autocomplete': 'street-address', 'placeholder': _('Street, building, apartment')}),
            'city': forms.TextInput(attrs={'autocomplete': 'address-level2', 'list': 'city-list'}),
            'postal_code': forms.TextInput(attrs={'autocomplete': 'postal-code', 'inputmode': 'numeric'}),
        }

    def clean_phone(self):
        """Accept 0612345678, 06 12 34 56 78, +212 612-345-678... and save it as 0612345678."""
        phone = re.sub(r'[\s.\-()]', '', self.cleaned_data['phone'])  # remove spaces, dots, dashes
        if phone.startswith('+212'):
            phone = '0' + phone[4:]
        elif phone.startswith('00212'):
            phone = '0' + phone[5:]
        # Moroccan numbers: 0 + 5/6/7 + 8 digits
        if not re.fullmatch(r'0[5-7]\d{8}', phone):
            raise forms.ValidationError(_('Enter a Moroccan phone number, e.g. 06 12 34 56 78.'))
        return phone

    def clean_postal_code(self):
        code = self.cleaned_data['postal_code'].strip()
        if code and not re.fullmatch(r'\d{5}', code):
            raise forms.ValidationError(_('A postal code has 5 digits, e.g. 20000.'))
        return code
