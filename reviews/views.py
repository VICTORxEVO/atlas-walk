from urllib.parse import quote

from django.contrib import messages
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils.translation import gettext as _
from django.views.decorators.http import require_POST

from catalog.models import Product
from catalog.views import product_detail

from .forms import ReviewForm
from .models import Review


def _product_reviews_url(product):
    return product.get_absolute_url() + '#reviews'  # #reviews jumps to the reviews section


def _login_then_back(product):
    """
    Guests are sent to the login page, then back to the PRODUCT page.
    (We don't use @login_required here: it would send them back to this
    POST-only address, which can't be opened as a normal page.)
    """
    return redirect(f"{reverse('accounts:login')}?next={quote(_product_reviews_url(product))}")


@require_POST
def submit_review(request, slug):
    """Write a new review, or update your existing one (one per product)."""
    product = get_object_or_404(Product.objects.active(), slug=slug)
    if not request.user.is_authenticated:
        return _login_then_back(product)

    existing = Review.objects.filter(product=product, user=request.user).first()
    form = ReviewForm(request.POST, instance=existing)
    if form.is_valid():
        # update_or_create avoids a 500 IntegrityError if the user double-clicks Submit
        Review.objects.update_or_create(
            product=product,
            user=request.user,
            defaults={
                'rating': form.cleaned_data['rating'],
                'title': form.cleaned_data['title'],
                'body': form.cleaned_data['body'],
            },
        )
        messages.success(request, _('Your review was updated.') if existing else _('Thank you for your review!'))
        return redirect(_product_reviews_url(product))

    # Errors: show the product page again, with the messages and the typed text
    response = product_detail(request, slug, review_form=form)
    response.status_code = 400
    return response


@require_POST
def delete_review(request, slug):
    product = get_object_or_404(Product.objects.active(), slug=slug)
    if not request.user.is_authenticated:
        return _login_then_back(product)
    # Filtering by user=request.user means you can only ever delete YOUR review
    deleted, _details = Review.objects.filter(product=product, user=request.user).delete()
    if deleted:
        messages.info(request, _('Your review was deleted.'))
    return redirect(_product_reviews_url(product))
