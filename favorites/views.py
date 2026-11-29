from urllib.parse import quote

from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from cart.views import wants_json
from catalog.models import Product
from catalog.views import _products_for_cards

from .models import Favorite


@require_POST
def toggle(request, product_id):
    """The ♥ button: save the product if it isn't saved yet, otherwise remove it."""
    product = get_object_or_404(Product.objects.active(), id=product_id)

    # The page the button was on (only our own site), to come back to it
    back = request.POST.get('next', '')
    if not url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()},
                                           require_https=request.is_secure()):
        back = product.get_absolute_url()

    if not request.user.is_authenticated:
        # Favorites belong to an account: go sign in, then come back to this page
        login_url = f"{reverse('accounts:login')}?next={quote(back)}"
        if wants_json(request):
            return JsonResponse({
                'ok': False, 'login_url': login_url,
                'message': _('Sign in to save your favorites.'),
                'link_label': _('Sign in'),
            }, status=401)
        return redirect(login_url)

    # get_or_create: one query that finds the row, or makes it if it's missing
    favorite, created = Favorite.objects.get_or_create(user=request.user, product=product)
    if not created:
        favorite.delete()
    message = _('Saved to your favorites.') if created else _('Removed from your favorites.')

    if wants_json(request):
        count = request.user.favorites.filter(product__is_active=True).count()
        return JsonResponse({
            'ok': True, 'saved': created, 'message': message,
            # ngettext picks singular or plural ("1 saved product" / "3 saved products")
            'count_text': ngettext('%(n)d saved product', '%(n)d saved products', count) % {'n': count},
            'link': {'href': reverse('favorites:list'), 'label': _('View favorites')} if created else None,
        })
    messages.success(request, message)
    return redirect(back)


@login_required
def favorite_list(request):
    # The ids in the order they were saved (newest first, see Favorite.Meta)
    ids = list(request.user.favorites.values_list('product_id', flat=True))
    products = {p.id: p for p in _products_for_cards().filter(id__in=ids)}
    # Keep the "newest first" order, and skip products that were hidden
    favorite_products = [products[i] for i in ids if i in products]
    return render(request, 'favorites/list.html', {'products': favorite_products})
