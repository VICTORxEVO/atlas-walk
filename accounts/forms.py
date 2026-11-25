from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm
from django.core.validators import MaxLengthValidator
from django.db.models import Q
from django.utils.translation import gettext_lazy as _

User = get_user_model()


class SignUpForm(UserCreationForm):
    """
    Sign up with a first name, an email and a password (typed twice).
    UserCreationForm already checks the two passwords match and runs the
    password rules from settings.py (length, too common, etc.).
    """

    first_name = forms.CharField(label=_('First name'), max_length=150)
    # max 150: the email is also saved as the username, which allows 150 characters
    email = forms.EmailField(label=_('Email'), max_length=150)

    class Meta:
        model = User
        fields = ['first_name', 'email']

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        # Also check usernames, because we use the email as the username
        if User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email)).exists():
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        # Django's User needs a unique "username": we simply use the email
        user.username = user.email
        if commit:
            user.save()
        return user


class EmailLoginForm(AuthenticationForm):
    """The normal login form, with the first box labelled "Email"."""

    username = forms.CharField(
        label=_('Email'),
        widget=forms.TextInput(attrs={'autofocus': True, 'autocomplete': 'email', 'inputmode': 'email'}),
    )
    error_messages = {
        **AuthenticationForm.error_messages,
        'invalid_login': _('Wrong email or password. Please try again.'),
    }


class ProfileForm(forms.ModelForm):
    """Edit your name and email on the account page."""

    class Meta:
        model = User
        fields = ['first_name', 'last_name', 'email']
        labels = {'first_name': _('First name'), 'last_name': _('Last name'), 'email': _('Email')}

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields['email'].required = True
        self.fields['first_name'].required = True
        if '@' in self.instance.username:
            # Same limit as at sign up, because the email is copied into the username
            self.fields['email'].validators.append(MaxLengthValidator(150))
            self.fields['email'].widget.attrs['maxlength'] = 150

    def clean_email(self):
        email = self.cleaned_data['email'].strip().lower()
        taken = (
            User.objects.filter(Q(email__iexact=email) | Q(username__iexact=email))
            .exclude(pk=self.instance.pk).exists()
        )
        if taken:
            raise forms.ValidationError(_('An account with this email already exists.'))
        return email

    def save(self, commit=True):
        user = super().save(commit=False)
        # Keep username = email for shoppers who signed up with an email
        if '@' in user.username:
            user.username = user.email
        if commit:
            user.save()
        return user
