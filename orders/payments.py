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
from datetime import timedelta
from decimal import Decimal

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


class PaymentsNotConfigured(Exception):
    """No Stripe key in .env yet."""


def payments_ready():
    return settings.STRIPE_SECRET_KEY.startswith('sk_test_')


def to_cents(amount: Decimal) -> int:
    """Stripe wants amounts in the smallest unit: 249.00 MAD -> 24900 (centimes)."""
    return int((amount * 100).quantize(Decimal('1')))


def create_checkout_session(request, order):
    """Ask Stripe for a payment page for this order. Returns the Stripe session."""
    # Only TEST keys are accepted: this is a portfolio shop, never real money
    if not payments_ready():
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
    """Close a Stripe payment page, so a cancelled order can't be paid later."""
    try:
        stripe.checkout.Session.expire(session_id, api_key=settings.STRIPE_SECRET_KEY)
    except stripe.StripeError:
        pass  # already expired or completed: nothing to do


@transaction.atomic  # all of this succeeds together, or nothing is saved
def mark_order_paid(order_id, payment_intent=''):
    """
    Mark the order as paid and take the bought pieces out of the stock.

    Safe to call twice (the success page AND the webhook may both call it):
    select_for_update() locks the order row, and a paid order is skipped.
    """
    order = Order.objects.select_for_update().get(pk=order_id)
    if order.status != Order.Status.PENDING:
        return order

    for item in order.items.all():
        if item.variant_id:
            # F('stock') = "the value in the database right now", so two
            # orders at the same moment can't both read the old stock.
            # Greatest(..., 0): the stock never goes below zero.
            ProductVariant.objects.filter(pk=item.variant_id).update(
                stock=Greatest(F('stock') - item.quantity, 0),
            )
    order.status = Order.Status.PAID
    order.paid_at = timezone.now()
    order.stripe_payment_intent = payment_intent or ''
    order.save(update_fields=['status', 'paid_at', 'stripe_payment_intent'])
    return order
