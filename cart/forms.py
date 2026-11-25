from django import forms
from django.conf import settings


class AddToCartForm(forms.Form):
    """What the product page sends: which product, size, color and how many."""

    product = forms.IntegerField(min_value=1)
    size = forms.IntegerField(min_value=1)
    color = forms.IntegerField(min_value=1)
    quantity = forms.IntegerField(min_value=1, max_value=settings.CART_MAX_QUANTITY, initial=1)


class UpdateCartForm(forms.Form):
    """
    What the cart page sends: the quantity of one line (0 = remove),
    and optionally a step (-1 or +1) when the −/+ buttons are clicked.
    """

    quantity = forms.IntegerField(min_value=0, max_value=settings.CART_MAX_QUANTITY)
    step = forms.TypedChoiceField(
        choices=[('-1', '-1'), ('0', '0'), ('1', '1')], coerce=int, required=False, empty_value=0,
    )

    def new_quantity(self):
        return max(0, self.cleaned_data['quantity'] + self.cleaned_data['step'])
