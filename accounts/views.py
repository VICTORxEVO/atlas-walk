"""
Account views.

Django already has ready-made views for login, logout, password change and
password reset (django.contrib.auth.views). We reuse them in urls.py and only
write the two that don't exist: sign up and the account page.
"""
from django.contrib import messages
from django.contrib.auth import login
from django.contrib.auth.decorators import login_required
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from .forms import ProfileForm, SignUpForm


def signup(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    # ?next=/en/cart/ -> go back there after signing up (only our own pages)
    next_url = request.POST.get('next') or request.GET.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()}):
        next_url = ''

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            user = form.save()
            # Log the new user in right away. The cart in the session is kept.
            login(request, user, backend='accounts.backends.EmailOrUsernameBackend')
            messages.success(request, _('Welcome to Atlas Walk, %(name)s!') % {'name': user.first_name})
            return redirect(next_url or 'accounts:dashboard')
    else:
        form = SignUpForm()
    return render(request, 'accounts/signup.html', {'form': form, 'next': next_url})


# login_required: visitors who are not logged in are sent to the login page
@login_required
def dashboard(request):
    if request.method == 'POST':
        form = ProfileForm(request.POST, instance=request.user)
        if form.is_valid():
            form.save()
            messages.success(request, _('Your details were saved.'))
            # Redirect after POST: refreshing the page won't send the form again
            return redirect('accounts:dashboard')
    else:
        form = ProfileForm(instance=request.user)
    return render(request, 'accounts/dashboard.html', {'form': form})
