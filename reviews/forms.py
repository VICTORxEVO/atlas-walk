from django import forms
from django.utils.translation import gettext_lazy as _

from .models import Review


class ReviewForm(forms.ModelForm):
    # 5 radio buttons, shown as stars by CSS. Listed 5 -> 1 on purpose: the
    # CSS trick that lights up "this star and the ones before it" needs it.
    rating = forms.TypedChoiceField(
        label=_('Your rating'),
        choices=[(n, n) for n in range(5, 0, -1)],
        coerce=int,
        widget=forms.RadioSelect,
        error_messages={'required': _('Please choose from 1 to 5 stars.')},
    )

    class Meta:
        model = Review
        fields = ['rating', 'title', 'body']
        labels = {'title': _('Title (optional)'), 'body': _('Your review')}
        widgets = {
            'title': forms.TextInput(attrs={'placeholder': _('e.g. Perfect for long runs')}),
            'body': forms.Textarea(attrs={
                'rows': 4,
                'placeholder': _('How is the fit, the fabric, the comfort?'),
            }),
        }
