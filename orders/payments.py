"""
Everything that talks to Stripe lives here, so the views stay simple.

How a payment works (Stripe Checkout):
  1. We create the order in OUR database (status "Awaiting payment").
  2. We ask Stripe for a "Checkout Session": a payment page hosted by Stripe.
  3. The customer types their card on STRIPE's page, never on ours. So card
     numbers never touch our server (much safer, and simpler for us).
  4. Stripe sends the customer back to our "success" page. We ask Stripe
     "is this session really paid?" before marking the order as paid,
     because anybody could open the success URL by hand.
  5. (Optional) Stripe also calls our webhook in the background, in case the
     customer closes the tab before coming back.
"""
import logging
import secrets
from datetime import timedelta
from decimal import Decimal
from types import SimpleNamespace

import stripe
from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.db.models.functions import Greatest
from django.urls import reverse
from django.utils import timezone
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from catalog.models import ProductVariant

from .models import Order

logger = logging.getLogger(__name__)


class PaymentsNotConfigured(Exception):
    """No Stripe key in .env yet."""


def provider():
    """Which payment page to use: Stripe test mode, or the local test page (development only)."""
    if settings.STRIPE_SECRET_KEY.startswith('sk_test_'):
        return 'stripe'
    if settings.DEBUG:
        return 'local'  # DEBUG is off on a real server, so this never runs online
    return None


def payments_ready():
    return provider() is not None


def to_cents(amount: Decimal) -> int:
    """Stripe wants amounts in the smallest unit: 249.00 MAD -> 24900 (centimes)."""
    return int((amount * 100).quantize(Decimal('1')))


def create_checkout_session(request, order):
    """Ask Stripe for a payment page for this order. Returns the Stripe session."""
    if provider() == 'local':
        # Local test page: no Stripe involved, just a fake session id and our own page
        order.stripe_session_id = f'local_{order.pk}_{secrets.token_hex(8)}'
        order.save(update_fields=['stripe_session_id'])
        return SimpleNamespace(id=order.stripe_session_id, url=reverse('orders:local_pay', args=[order.pk]))

    # Only TEST keys are accepted: this is a portfolio shop, never real money
    if provider() != 'stripe':
        raise PaymentsNotConfigured

    line_items = [
        {
            'price_data': {
                'currency': settings.CURRENCY.lower(),  # 'mad'
                'unit_amount': to_cents(item.unit_price),
                'product_data': {'name': f'{item.product_name} ({item.size}, {item.color})'},
            },
            'quantity': item.quantity,
        }
        for item in order.items.all()
    ]
    language = get_language()
    session = stripe.checkout.Session.create(
        api_key=settings.STRIPE_SECRET_KEY,
        mode='payment',
        line_items=line_items,
        shipping_options=[{
            'shipping_rate_data': {
                'type': 'fixed_amount',
                'fixed_amount': {'amount': to_cents(order.shipping), 'currency': settings.CURRENCY.lower()},
                'display_name': _('Delivery in Morocco'),
            },
        }],
        customer_email=order.user.email or None,
        # Both are ways to find our order again from Stripe's side
        client_reference_id=str(order.pk),
        metadata={'order_id': str(order.pk)},
        # {CHECKOUT_SESSION_ID} is replaced by Stripe with the real session id
        success_url=request.build_absolute_uri(reverse('orders:success')) + '?session_id={CHECKOUT_SESSION_ID}',
        cancel_url=request.build_absolute_uri(reverse('orders:cancel', args=[order.pk])),
        locale=language if language in ('en', 'fr') else 'auto',
        # The payment page closes after 1 hour (Stripe's minimum is 30 minutes)
        expires_at=int((timezone.now() + timedelta(hours=1)).timestamp()),
    )
    order.stripe_session_id = session.id
    order.save(update_fields=['stripe_session_id'])
    return session


def retrieve_session(session_id):
    return stripe.checkout.Session.retrieve(session_id, api_key=settings.STRIPE_SECRET_KEY)


def expire_session(session_id):
    """
    Close a Stripe payment page, so a cancelled order can't be paid later.
    Returns False if Stripe says the session was already paid.
    """
    if not session_id.startswith('cs_'):
        return True  # local test page: nothing to close on Stripe's side
    try:
        stripe.checkout.Session.expire(session_id, api_key=settings.STRIPE_SECRET_KEY)
        return True
    except stripe.StripeError:
        # May already be expired OR already paid: check before cancelling the order
        try:
            session = retrieve_session(session_id)
        except stripe.StripeError:
            return True
        return getattr(session, 'payment_status', None) != 'paid'


def _lock_order_variants(items):
    variant_ids = [item.variant_id for item in items if item.variant_id]
    if not variant_ids:
        return {}
    return {
        v.pk: v
        for v in ProductVariant.objects.select_for_update().filter(pk__in=variant_ids)
    }


def deduct_order_stock(order):
    """
    Subtract bought quantities from variant stock (must be called inside transaction.atomic).

    If there isn't enough left, the missing pieces are noted on the item and
    order.oversold is set. The caller saves the order.
    """
    items = list(order.items.all())
    variants = _lock_order_variants(items)
    order.oversold = False
    for item in items:
        if item.variant_id:
            variant = variants.get(item.variant_id)
            item.short_quantity = max(item.quantity - variant.stock, 0) if variant else 0
            item.save(update_fields=['short_quantity'])
            if item.short_quantity:
                order.oversold = True
                logger.error(
                    'Oversold variant %s on order %s (stock=%s, bought=%s)',
                    item.variant_id, order.pk, variant.stock, item.quantity,
                )
            # F('stock') = "the value in the database right now", so two
            # orders at the same moment can't both read the old stock.
            # Greatest(..., 0): the stock never goes below zero.
            ProductVariant.objects.filter(pk=item.variant_id).update(
                stock=Greatest(F('stock') - item.quantity, 0),
            )


def restock_order(order):
    """Return bought quantities back to variant stock (must be called inside transaction.atomic)."""
    items = list(order.items.all())
    _lock_order_variants(items)
    order.oversold = False
    for item in items:
        if item.variant_id:
            # Only give back what was really taken (not the missing pieces)
            ProductVariant.objects.filter(pk=item.variant_id).update(
                stock=F('stock') + item.quantity - item.short_quantity,
            )
            item.short_quantity = 0
            item.save(update_fields=['short_quantity'])


@transaction.atomic  # all of this succeeds together, or nothing is saved
def mark_order_paid(order_id, payment_intent=''):
    """
    Mark the order as paid and take the bought pieces out of the stock.

    Safe to call twice (the success page AND the webhook may both call it):
    select_for_update() locks the order row, and a paid order is skipped.
    Also recovers an order that was marked cancelled right as payment succeeded.
    An order with a paid_at date was already paid once: if the owner cancelled
    it since, it stays cancelled (Stripe still says "paid", even after a refund).
    """
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.is_paid or order.paid_at:
        return order

    deduct_order_stock(order)
    order.status = Order.Status.PAID
    order.paid_at = timezone.now()
    order.stripe_payment_intent = payment_intent or ''
    order.save(update_fields=['status', 'paid_at', 'stripe_payment_intent', 'oversold'])
    return order
