"""
Account views.

Django already has ready-made views for login, logout, password change and
password reset (django.contrib.auth.views). We reuse them in urls.py and only
write the two that don't exist: sign up and the account page.
"""
from django.contrib import messages
from django.contrib.auth import get_user_model, login
from django.contrib.auth.decorators import login_required
from django.db import IntegrityError
from django.shortcuts import redirect, render
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _

from catalog.models import Product

from .forms import ProfileForm, SignUpForm


def signup(request):
    if request.user.is_authenticated:
        return redirect('accounts:dashboard')

    # ?next=/en/cart/ -> go back there after signing up (only our own pages)
    next_url = request.POST.get('next') or request.GET.get('next', '')
    if not url_has_allowed_host_and_scheme(next_url, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        next_url = ''

    if request.method == 'POST':
        form = SignUpForm(request.POST)
        if form.is_valid():
            try:
                user = form.save()
            except IntegrityError:
                form.add_error('email', _('An account with this email already exists.'))
            else:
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
        # Edit a COPY of the user loaded from the database. A ModelForm copies the
        # typed values onto its instance even when the form has errors, so editing
        # request.user directly made the header show a name that was never saved.
        user = get_user_model().objects.get(pk=request.user.pk)
        form = ProfileForm(request.POST, instance=user)
        if form.is_valid():
            try:
                form.save()
            except IntegrityError:
                form.add_error('email', _('An account with this email already exists.'))
            else:
                messages.success(request, _('Your details were saved.'))
                # Redirect after POST: refreshing the page won't send the form again
                return redirect('accounts:dashboard')
    else:
        form = ProfileForm(instance=request.user)

    # The last 4 saved products, for the little preview
    favorite_products = (
        Product.objects.active()
        .filter(favorited_by__user=request.user)
        .prefetch_related('images')
        .order_by('-favorited_by__created_at')[:4]
    )
    return render(request, 'accounts/dashboard.html', {
        'form': form,
        'favorite_products': favorite_products,
        'favorite_count': request.user.favorites.filter(product__is_active=True).count(),
        # The last 3 real orders (not the unpaid or cancelled ones)
        'recent_orders': request.user.orders.exclude(status__in=['pending', 'cancelled'])[:3],
    })
