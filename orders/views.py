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
from django.utils.translation import gettext as _
from django.views.decorators.csrf import csrf_exempt
from django.views.decorators.http import require_POST

from cart.cart import Cart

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


@login_required
def checkout(request):
    cart = Cart(request)
    lines = cart.lines()
    if not lines:
        messages.info(request, _('Your cart is empty.'))
        return redirect('cart:detail')

    if request.method == 'POST':
        form = CheckoutForm(request.POST)

        # Check the stock again: someone else may have bought the last piece
        short = [line for line in lines if line['quantity'] > line['variant'].stock]
        if short:
            for line in short:
                cart.set(line['variant'], line['variant'].stock)  # lower to what's left (0 = remove)
            messages.warning(request, _('Some items sold out while you were shopping. We updated your cart, please check it.'))
            return redirect('cart:detail')

        if not payments.payments_ready():
            messages.error(request, _('Payments are not set up yet (missing Stripe test key).'))
        elif form.is_valid():
            # transaction.atomic: the order and ALL its items are saved together, or none
            with transaction.atomic():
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

    if order.status == Order.Status.PENDING and session_id.startswith('cs_'):
        # Never trust the URL alone: ask Stripe if it's really paid
        try:
            session = payments.retrieve_session(session_id)
        except stripe.StripeError:
            session = None
        if session is not None and session.payment_status == 'paid':
            order = payments.mark_order_paid(order.pk, session.payment_intent)

    # Empty the cart once, for the order this browser was paying
    if order.is_paid and request.session.get(CHECKOUT_SESSION_KEY) == order.pk:
        Cart(request).clear()
        del request.session[CHECKOUT_SESSION_KEY]

    return render(request, 'orders/success.html', {'order': order})


@login_required
def local_pay(request, pk):
    """
    The local TEST payment page. It looks like a card form, but nothing is
    charged. It only exists when DEBUG is on and no Stripe key is set.
    """
    if payments.provider() != 'local':
        raise Http404
    order = get_object_or_404(Order, pk=pk, user=request.user)
    if order.status != Order.Status.PENDING:
        return redirect(f"{reverse('orders:success')}?session_id={order.stripe_session_id}")

    if request.method == 'POST':
        card = re.sub(r'\s', '', request.POST.get('card_number', ''))
        cvc = request.POST.get('cvc', '').strip()
        if card == '4242424242424242' and re.fullmatch(r'\d{3}', cvc) and request.POST.get('expiry', '').strip():
            payments.mark_order_paid(order.pk, 'local_test')
            return redirect(f"{reverse('orders:success')}?session_id={order.stripe_session_id}")
        messages.error(request, _('Card declined. Use the test card 4242 4242 4242 4242, any future date and any 3-digit CVC.'))
    return render(request, 'orders/local_pay.html', {'order': order})


@login_required
def checkout_cancel(request, pk):
    """The customer clicked "back" on Stripe's page: the cart is still here."""
    order = get_object_or_404(Order, pk=pk, user=request.user)
    if order.status == Order.Status.PENDING:
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status'])
        if order.stripe_session_id:
            payments.expire_session(order.stripe_session_id)
    request.session.pop(CHECKOUT_SESSION_KEY, None)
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
