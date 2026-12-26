import logging
import re

import stripe
from django.conf import settings
from django.contrib import messages
from django.contrib.auth.decorators import login_required
from django.db import transaction
from django.http import Http404, HttpResponse, HttpResponseRedirect
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import gettext as _
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from cart.cart import Cart
from catalog.models import ProductVariant

from . import payments
from .forms import MOROCCAN_CITIES, CheckoutForm
from .models import Order, OrderItem

logger = logging.getLogger(__name__)
CHECKOUT_SESSION_KEY = 'checkout_order_id'  # which order this browser is paying


def _initial_address(user):
    """Pre-fill the form with the address of the last order, or the account name."""
    last = user.orders.exclude(status=Order.Status.PENDING).first()
    if last:
        return {f: getattr(last, f) for f in ['full_name', 'phone', 'address', 'city', 'postal_code']}
    return {'full_name': user.get_full_name()}


def _valid_expiry(value):
    """True for MM/YY or MM/YYYY in the current month or later."""
    match = re.fullmatch(r'\s*(0[1-9]|1[0-2])\s*/\s*(\d{2}|\d{4})\s*', value or '')
    if not match:
        return False
    month, year = int(match.group(1)), int(match.group(2))
    if year < 100:
        year += 2000
    today = timezone.localdate()
    return (year, month) >= (today.year, today.month)


def _sync_cart_to_stock(request, cart, lines):
    """If any cart line exceeds current stock, adjust the cart and return True."""
    short = [line for line in lines if line['quantity'] > line['variant'].stock]
    if not short:
        return False
    for line in short:
        cart.set(line['variant'], line['variant'].stock)  # lower to what's left (0 = remove)
    messages.warning(
        request,
        _('Some items sold out while you were shopping. We updated your cart, please check it.'),
    )
    return True


def _success_url(order):
    return f"{reverse('orders:success')}?session_id={order.stripe_session_id}"


def _close_order(order):
    """
    Close the payment page of an unpaid order, so it can't be paid later.
    Returns False if the order turns out to be paid already.
    """
    if order.status == Order.Status.PENDING:
        if order.stripe_session_id and not payments.expire_session(order.stripe_session_id):
            return False
        # The filter re-checks the status: never cancel an order paid a moment ago
        Order.objects.filter(pk=order.pk, status=Order.Status.PENDING).update(status=Order.Status.CANCELLED)
        order.refresh_from_db()
    return not order.is_paid


@login_required
@never_cache  # "Back" must ask the server again, not show an old copy
def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, _('Your cart is empty.'))
        return redirect('cart:detail')

    # The order this browser was already paying (e.g. in another tab). If it's
    # paid, show it instead of selling the same cart a second time.
    previous = request.user.orders.filter(pk=request.session.get(CHECKOUT_SESSION_KEY)).first()
    if previous and previous.is_paid:
        return redirect(_success_url(previous))

    # Check stock on both GET and POST so visitors don't fill out the form for sold-out items
    if _sync_cart_to_stock(request, cart, lines):
        return redirect('cart:detail')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)

        if not payments.payments_ready():
            messages.error(request, _('Payments are not set up yet (missing Stripe test key).'))
        elif form.is_valid():
            # One cart = one payment page: close the older one before opening a new one
            if previous and not _close_order(previous):
                return redirect(_success_url(previous))

            # transaction.atomic: lock variants, re-check stock, and save order + items together
            with transaction.atomic():
                locked_variants = {
                    v.pk: v
                    for v in ProductVariant.objects.select_for_update().filter(
                        pk__in=[line['variant'].pk for line in lines]
                    )
                }
                for line in lines:
                    fresh = locked_variants.get(line['variant'].pk)
                    line['variant'].stock = fresh.stock if fresh else 0
                if _sync_cart_to_stock(request, cart, lines):
                    return redirect('cart:detail')

                order = form.save(commit=False)
                order.user = request.user
                order.subtotal, order.shipping, order.total = cart.subtotal, cart.shipping, cart.total
                order.save()
                OrderItem.objects.bulk_create([
                    OrderItem(
                        order=order, product=line['product'], variant=line['variant'],
                        product_name=line['product'].name, size=line['variant'].size.name,
                        color=line['variant'].color.name, unit_price=line['unit_price'],
                        quantity=line['quantity'],
                    )
                    for line in lines
                ])
            try:
                session = payments.create_checkout_session(request, order)
            except stripe.StripeError as error:
                logger.warning('Stripe error for order %s: %s', order.pk, error)
                order.status = Order.Status.CANCELLED
                order.save(update_fields=['status'])
                messages.error(request, _('The payment page could not be opened. Please try again.'))
            else:
                request.session[CHECKOUT_SESSION_KEY] = order.pk
                # 303 = "go there with a GET", what Stripe recommends after a POST
                response = HttpResponseRedirect(session.url)
                response.status_code = 303
                return response
    else:
        form = CheckoutForm(initial=_initial_address(request.user))

    return render(request, 'orders/checkout.html', {
        'form': form,
        'cart': cart,
        'lines': lines,
        'cities': MOROCCAN_CITIES,
        'payments_ready': payments.payments_ready(),
    })


@login_required
def checkout_success(request):
    """Stripe sends the customer here after paying: ?session_id=cs_test_..."""
    session_id = request.GET.get('session_id', '')
    if not session_id.startswith(('cs_', 'local_')):
        raise Http404
    # user=request.user: you can only ever see YOUR order
    order = get_object_or_404(Order, stripe_session_id=session_id, user=request.user)

    if not order.is_paid and session_id.startswith('cs_'):
        # Never trust the URL alone: ask Stripe if it's really paid
        try:
            session = payments.retrieve_session(session_id)
        except stripe.StripeError:
            session = None
        if session is not None and session.payment_status == 'paid':
            order = payments.mark_order_paid(order.pk, session.payment_intent)

    if order.status == Order.Status.CANCELLED:
        messages.info(request, _('Payment cancelled. Your cart is still here.'))
        return redirect('cart:detail')

    # Take the bought items out of the cart once, for the order this browser was paying
    if order.is_paid and request.session.get(CHECKOUT_SESSION_KEY) == order.pk:
        Cart(request).remove_bought(order.items.all())
        del request.session[CHECKOUT_SESSION_KEY]

    return render(request, 'orders/success.html', {'order': order})


@login_required
@never_cache
def local_pay(request, pk):
    """
    The local TEST payment page. It looks like a card form, but nothing is
    charged. It only exists when DEBUG is on and no Stripe key is set.
    """
    if payments.provider() != 'local':
        raise Http404
    order = get_object_or_404(Order, pk=pk, user=request.user)
    if order.is_paid:
        return redirect(_success_url(order))
    if order.status != Order.Status.PENDING:
        messages.info(request, _('This payment page is no longer open, so no payment was taken. Please check your cart.'))
        return redirect('cart:detail')

    if request.method == 'POST':
        card = re.sub(r'\s', '', request.POST.get('card_number', ''))
        cvc = request.POST.get('cvc', '').strip()
        expiry = request.POST.get('expiry', '')
        if card == '4242424242424242' and re.fullmatch(r'\d{3}', cvc) and _valid_expiry(expiry):
            with transaction.atomic():
                items = list(order.items.select_related('variant'))
                locked = {
                    v.pk: v
                    for v in ProductVariant.objects.select_for_update().filter(
                        pk__in=[i.variant_id for i in items if i.variant_id],
                        product__is_active=True,
                    )
                }
                unavailable = any(
                    not i.variant_id
                    or locked.get(i.variant_id) is None
                    or locked[i.variant_id].stock < i.quantity
                    for i in items
                )
                if unavailable:
                    order.status = Order.Status.CANCELLED
                    order.save(update_fields=['status'])
                    cart = Cart(request)
                    if not _sync_cart_to_stock(request, cart, cart.lines()):
                        messages.warning(
                            request,
                            _('Some items sold out while you were shopping. We updated your cart, please check it.'),
                        )
                    return redirect('cart:detail')
                payments.mark_order_paid(order.pk, 'local_test')
            return redirect(_success_url(order))
        messages.error(request, _('Card declined. Use the test card 4242 4242 4242 4242, any future date and any 3-digit CVC.'))
    return render(request, 'orders/local_pay.html', {'order': order})


@login_required
def checkout_cancel(request, pk):
    """The customer clicked "back" on Stripe's page: the cart is still here."""
    order = get_object_or_404(Order, pk=pk, user=request.user)
    if not _close_order(order):
        # Already paid (maybe right before the customer clicked back)
        return redirect(_success_url(order))
    # Forget it, unless this browser is now paying a newer order in another tab
    if request.session.get(CHECKOUT_SESSION_KEY) == order.pk:
        del request.session[CHECKOUT_SESSION_KEY]
    messages.info(request, _('Payment cancelled. Your cart is still here.'))
    return redirect('cart:detail')


@csrf_exempt  # Stripe can't send our CSRF token; we check Stripe's signature instead
@require_POST
def stripe_webhook(request):
    """
    Stripe calls this address in the background when a payment completes.
    The signature check proves the message really comes from Stripe.
    """
    if not settings.STRIPE_WEBHOOK_SECRET:
        return HttpResponse(status=400)
    try:
        event = stripe.Webhook.construct_event(
            request.body, request.headers.get('Stripe-Signature', ''), settings.STRIPE_WEBHOOK_SECRET,
        )
    except (ValueError, stripe.SignatureVerificationError):
        return HttpResponse(status=400)

    # Stripe objects are read with dots (session.id), not like a dict
    session = event.data.object
    if event.type in ('checkout.session.completed', 'checkout.session.async_payment_succeeded'):
        order = Order.objects.filter(stripe_session_id=session.id).first()
        if order and session.payment_status == 'paid':
            payments.mark_order_paid(order.pk, getattr(session, 'payment_intent', None) or '')
    elif event.type == 'checkout.session.expired':
        Order.objects.filter(stripe_session_id=session.id, status=Order.Status.PENDING) \
            .update(status=Order.Status.CANCELLED)
    return HttpResponse(status=200)  # 200 = "received, thanks" (otherwise Stripe retries)


# ---------- Order history ----------

@login_required
def order_list(request):
    orders = (
        request.user.orders
        .exclude(status__in=[Order.Status.PENDING, Order.Status.CANCELLED])  # only real orders
        .prefetch_related('items')
    )
    return render(request, 'orders/list.html', {'orders': orders})


@login_required
def order_detail(request, pk):
    order = get_object_or_404(
        Order.objects.prefetch_related('items__product__images'),
        pk=pk, user=request.user,  # someone else's order -> 404, not "forbidden"
    )
    if order.status in (Order.Status.PENDING, Order.Status.CANCELLED):
        raise Http404
    return render(request, 'orders/detail.html', {'order': order})
