"""
Cart views.

Each "action" view (add / update / remove) works in TWO ways:
  * Called by JavaScript (fetch)  -> answers with JSON, the page doesn't reload.
  * Called by a normal HTML form  -> redirects to a page (works without JS).
"""
from django.conf import settings
from django.contrib import messages
from django.http import JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.utils.html import format_html
from django.utils.http import url_has_allowed_host_and_scheme
from django.utils.translation import gettext as _
from django.utils.translation import ngettext
from django.views.decorators.http import require_POST

from catalog.models import ProductVariant
from catalog.templatetags.store_tags import money

from .cart import Cart
from .forms import AddToCartForm, UpdateCartForm


def wants_json(request):
    """True when our JavaScript made the request (it sends Accept: application/json)."""
    return 'application/json' in request.headers.get('Accept', '')


def summary_data(cart):
    """The totals, already formatted ("249.00 MAD"), for JavaScript to display."""
    count = len(cart)
    if cart.free_shipping_remaining:
        # format_html escapes the amount safely before putting it in HTML
        free_text = format_html(
            _('Add <strong>{amount}</strong> more for free delivery'),
            amount=money(cart.free_shipping_remaining),
        )
    else:
        free_text = _('You get free delivery!')
    return {
        'count': count,
        # ngettext picks singular/plural correctly for each language
        'count_text': ngettext('%(n)s item', '%(n)s items', count) % {'n': count},
        'free_shipping_text': str(free_text),
        'subtotal': money(cart.subtotal),
        'shipping': money(cart.shipping) if cart.shipping else _('Free'),
        'total': money(cart.total),
        'free_shipping_remaining': money(cart.free_shipping_remaining),
        'free_shipping_progress': cart.free_shipping_progress,
        'is_free_shipping': cart.free_shipping_remaining == 0,
        'is_empty': len(cart) == 0,
    }


def cart_detail(request):
    cart = Cart(request)
    return render(request, 'cart/detail.html', {
        'cart': cart,
        'lines': cart.lines(),
        'cart_js_texts': {
            'error': _('Something went wrong. Please try again.'),
        },
    })


# require_POST: these views change data, so they refuse GET requests
# (a link or a search engine must never be able to change a cart).
@require_POST
def cart_add(request):
    form = AddToCartForm(request.POST)
    if not form.is_valid():
        if 'quantity' in form.errors and not ({'product', 'size', 'color'} & set(form.errors)):
            try:
                qty = int(request.POST.get('quantity', ''))
            except (TypeError, ValueError):
                qty = 0
            if qty > settings.CART_MAX_QUANTITY:
                return _error(
                    request,
                    _('Maximum %(n)s of this item per order.') % {'n': settings.CART_MAX_QUANTITY},
                )
            return _error(request, _('Invalid quantity.'))
        return _error(request, _('Please choose a size and a color.'))

    data = form.cleaned_data
    variant = (
        ProductVariant.objects
        .select_related('product', 'size', 'color')
        .filter(
            product_id=data['product'], product__is_active=True,
            size_id=data['size'], color_id=data['color'],
        )
        .first()
    )
    if variant is None or variant.stock == 0:
        return _error(request, _('Sorry, this size and color is sold out.'))

    cart = Cart(request)
    before = cart.items.get(str(variant.id), 0)
    after = cart.add(variant, data['quantity'])
    max_per_order = settings.CART_MAX_QUANTITY

    if after == before:
        if before >= max_per_order and variant.stock >= max_per_order:
            message = _('Maximum %(n)s of this item per order.') % {'n': max_per_order}
        else:
            message = _('You already have all our stock of this item in your cart.')
    elif after - before < data['quantity']:
        if after == max_per_order and variant.stock >= max_per_order:
            message = _('Only %(n)s more could be added (maximum %(max)s per order).') % {
                'n': after - before,
                'max': max_per_order,
            }
        else:
            message = _('Only %(n)s more could be added (limited stock).') % {'n': after - before}
    else:
        message = _('Added to your cart.')

    if wants_json(request):
        image = variant.product.main_image
        return JsonResponse({
            'ok': after > before,
            'message': message,
            'item': {
                'name': variant.product.name,
                'details': f'{variant.color.name} · {variant.size.name}',
                'image': image.image.url if image else '',
                'price': money(variant.product.price),
            },
            'summary': summary_data(cart),
        })
    if after == before:
        messages.warning(request, message)
    elif after - before < data['quantity']:
        messages.warning(request, message)
    else:
        messages.success(request, message)
    return redirect('cart:detail')


@require_POST
def cart_update(request, variant_id):
    variant = get_object_or_404(ProductVariant.objects.select_related('product'), id=variant_id)
    form = UpdateCartForm(request.POST)
    if not form.is_valid():
        return _error(request, _('Invalid quantity.'))

    cart = Cart(request)
    if not variant.product.is_active:
        cart.remove(variant.id)
        message = _('Sorry, this size and color is sold out.')
        if wants_json(request):
            return JsonResponse({
                'ok': True,
                'quantity': 0,
                'max_quantity': 0,
                'line_total': money(0),
                'message': message,
                'summary': summary_data(cart),
            })
        messages.warning(request, message)
        return redirect('cart:detail')

    wanted = form.new_quantity()
    kept = cart.set(variant, wanted)
    max_per_order = settings.CART_MAX_QUANTITY
    max_quantity = min(variant.stock, max_per_order)
    limited = kept < wanted

    if not limited:
        limit_message = ''
    elif variant.stock == 0:
        limit_message = _('Sorry, this size and color is sold out.')
    elif kept == max_per_order and variant.stock >= max_per_order:
        limit_message = _('Maximum %(n)s of this item per order.') % {'n': max_per_order}
    else:
        limit_message = _('Only %(n)s left in stock.') % {'n': variant.stock}

    if wants_json(request):
        return JsonResponse({
            'ok': True,
            'quantity': kept,
            'max_quantity': max_quantity,
            'line_total': money(variant.product.price * kept),
            'message': limit_message,
            'summary': summary_data(cart),
        })
    if limited:
        messages.warning(request, limit_message)
    return redirect('cart:detail')


@require_POST
def cart_remove(request, variant_id):
    cart = Cart(request)
    cart.remove(variant_id)
    if wants_json(request):
        return JsonResponse({'ok': True, 'summary': summary_data(cart)})
    messages.info(request, _('Item removed.'))
    return redirect('cart:detail')


def _error(request, message):
    if wants_json(request):
        return JsonResponse({'ok': False, 'message': message}, status=400)
    messages.error(request, message)
    # Go back to the page the visitor came from, but ONLY if it's on our own
    # site (never redirect to an address from outside: "open redirect" attack)
    back = request.META.get('HTTP_REFERER', '')
    if url_has_allowed_host_and_scheme(back, allowed_hosts={request.get_host()},
                                       require_https=request.is_secure()):
        return redirect(back)
    return redirect('cart:detail')
