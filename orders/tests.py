"""
Tests for checkout and orders (step 8).

We never call the real Stripe in tests: unittest.mock.patch replaces the
Stripe functions with fakes that answer instantly. Tests stay fast, work
offline, and never create anything in a Stripe account.
"""
import hashlib
import hmac
import json
import time
from decimal import Decimal
from types import SimpleNamespace
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Color, Product, ProductVariant, Size
from reviews.models import Review

from .forms import CheckoutForm
from .models import Order
from .payments import mark_order_paid, to_cents

User = get_user_model()
ADDRESS = {'full_name': 'Sara Amrani', 'phone': '06 12 34 56 78', 'address': '12 Rue Atlas',
           'city': 'Marrakech', 'postal_code': '40000'}
FAKE_SESSION = SimpleNamespace(id='cs_test_123', url='https://checkout.stripe.com/c/pay/cs_test_123')
WEBHOOK_SECRET = 'whsec_test_secret'


@override_settings(STRIPE_SECRET_KEY='sk_test_fake', STRIPE_WEBHOOK_SECRET=WEBHOOK_SECRET)
class CheckoutTests(TestCase):
    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)
        self.product = Product.objects.create(category=Category.objects.create(name='Tees'),
                                              name='Atlas Tee', price=Decimal('249'))
        self.variant = ProductVariant.objects.create(
            product=self.product, size=Size.objects.create(name='M'),
            color=Color.objects.create(name='Olive', hex_code='#556B2F'), stock=5)
        self.user = User.objects.create_user('sara@example.com', 'sara@example.com', 'x-Pass-2026', first_name='Sara')
        self.client.force_login(self.user)

    def add_to_cart(self, quantity=2):
        self.client.post(reverse('cart:add'), {'product': self.product.id, 'size': self.variant.size_id,
                                               'color': self.variant.color_id, 'quantity': quantity})

    @patch('orders.payments.stripe.checkout.Session.create', return_value=FAKE_SESSION)
    def checkout(self, create, data=None):
        response = self.client.post(reverse('orders:checkout'), data or ADDRESS)
        return response, create

    # ---------- checkout ----------
    def test_checkout_needs_login_and_a_cart(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse('orders:checkout')).status_code, 302)
        self.client.force_login(self.user)
        self.assertRedirects(self.client.get(reverse('orders:checkout')), reverse('cart:detail'))

    def test_checkout_creates_order_and_goes_to_stripe(self):
        self.add_to_cart(2)
        response, create = self.checkout()
        self.assertRedirects(response, FAKE_SESSION.url, status_code=303, fetch_redirect_response=False)

        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PENDING)
        self.assertEqual(order.phone, '0612345678')  # cleaned up
        self.assertEqual((order.subtotal, order.shipping, order.total), (Decimal('498'), Decimal('30'), Decimal('528')))
        self.assertEqual(order.stripe_session_id, 'cs_test_123')
        item = order.items.get()
        self.assertEqual((item.product_name, item.size, item.color, item.quantity), ('Atlas Tee', 'M', 'Olive', 2))

        # What we asked Stripe for: amounts in centimes, in MAD
        sent = create.call_args.kwargs
        self.assertEqual(sent['line_items'][0]['price_data']['unit_amount'], 24900)
        self.assertEqual(sent['line_items'][0]['price_data']['currency'], 'mad')
        self.assertEqual(sent['shipping_options'][0]['shipping_rate_data']['fixed_amount']['amount'], 3000)
        # The stock is NOT taken yet: only once the payment is confirmed
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 5)

    def test_invalid_address_shows_errors_and_creates_nothing(self):
        self.add_to_cart()
        response, create = self.checkout(data={**ADDRESS, 'phone': '12345', 'postal_code': 'abc'})
        self.assertContains(response, 'Moroccan phone number')
        self.assertContains(response, '5 digits')
        create.assert_not_called()
        self.assertFalse(Order.objects.exists())

    def test_phone_formats(self):
        for good in ['0612345678', '+212 6 12 34 56 78', '00212-712-345-678', '05.22.12.34.56']:
            self.assertTrue(CheckoutForm({**ADDRESS, 'phone': good}).is_valid(), good)
        for bad in ['0812345678', '061234567', 'hello']:
            self.assertFalse(CheckoutForm({**ADDRESS, 'phone': bad}).is_valid(), bad)

    def test_sold_out_while_shopping(self):
        self.add_to_cart(3)
        self.variant.stock = 1
        self.variant.save()
        # Even opening the checkout page (GET) catches the stock change early
        get_response = self.client.get(reverse('orders:checkout'))
        self.assertRedirects(get_response, reverse('cart:detail'))
        self.assertEqual(self.client.session['cart'], {str(self.variant.id): 1})

        # And if stock drops again right before POST, POST also catches it
        self.variant.stock = 0
        self.variant.save()
        response, create = self.checkout()
        self.assertRedirects(response, reverse('cart:detail'))
        create.assert_not_called()
        self.assertNotIn('cart', self.client.session)

    @override_settings(STRIPE_SECRET_KEY='')
    def test_without_stripe_key_checkout_is_disabled(self):
        self.add_to_cart()
        self.assertContains(self.client.get(reverse('orders:checkout')), 'Payments are not set up yet')
        response, create = self.checkout()
        create.assert_not_called()
        self.assertFalse(Order.objects.exists())

    @override_settings(STRIPE_SECRET_KEY='sk_live_real_money')
    def test_live_keys_are_refused(self):
        self.add_to_cart()
        response, create = self.checkout()
        create.assert_not_called()

    # ---------- after paying ----------
    def pay(self, payment_status='paid'):
        self.add_to_cart(2)
        self.checkout()
        fake = SimpleNamespace(payment_status=payment_status, payment_intent='pi_123')
        with patch('orders.payments.stripe.checkout.Session.retrieve', return_value=fake):
            return self.client.get(reverse('orders:success'), {'session_id': 'cs_test_123'})

    def test_success_marks_paid_takes_stock_and_empties_cart(self):
        response = self.pay()
        self.assertContains(response, 'Thank you for your order')
        order = Order.objects.get()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertIsNotNone(order.paid_at)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)
        self.assertNotIn('cart', self.client.session)

    def test_unpaid_session_stays_pending(self):
        response = self.pay(payment_status='unpaid')
        self.assertContains(response, 'confirming your payment')
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)
        self.assertIn('cart', self.client.session)  # cart kept

    def test_paying_twice_only_takes_stock_once(self):
        self.pay()
        order = Order.objects.get()
        mark_order_paid(order.pk)  # e.g. the webhook arrives after the success page
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)

    def test_cannot_see_someone_elses_success_page(self):
        self.add_to_cart()
        self.checkout()
        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        self.client.force_login(other)
        response = self.client.get(reverse('orders:success'), {'session_id': 'cs_test_123'})
        self.assertEqual(response.status_code, 404)

    def test_cancel_keeps_cart(self):
        self.add_to_cart()
        self.checkout()
        order = Order.objects.get()
        with patch('orders.payments.stripe.checkout.Session.expire') as expire:
            response = self.client.get(reverse('orders:cancel', args=[order.pk]))
        self.assertRedirects(response, reverse('cart:detail'))
        expire.assert_called_once()
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertIn('cart', self.client.session)

    def test_cancel_after_payment_redirects_to_success_and_recovers_order(self):
        import stripe as stripe_sdk
        self.add_to_cart(2)
        self.checkout()
        order = Order.objects.get()
        paid_session = SimpleNamespace(payment_status='paid', payment_intent='pi_race')
        with patch('orders.payments.stripe.checkout.Session.expire',
                   side_effect=stripe_sdk.InvalidRequestError('Already complete', 'id')), \
             patch('orders.payments.stripe.checkout.Session.retrieve', return_value=paid_session):
            response = self.client.get(reverse('orders:cancel', args=[order.pk]))
        self.assertRedirects(
            response, f"{reverse('orders:success')}?session_id={order.stripe_session_id}",
            fetch_redirect_response=False,
        )
        # Webhook arriving on an order that was marked cancelled still marks it paid once
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status'])
        self.assertEqual(self.send_webhook(self.completed_event()).status_code, 200)
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)

    def test_success_handles_cancelled_stripe_order_cleanly(self):
        self.add_to_cart(1)
        self.checkout()
        order = Order.objects.get()
        order.status = Order.Status.CANCELLED
        order.save(update_fields=['status'])

        unpaid = SimpleNamespace(payment_status='unpaid', payment_intent='')
        with patch('orders.payments.stripe.checkout.Session.retrieve', return_value=unpaid):
            response = self.client.get(reverse('orders:success'), {'session_id': 'cs_test_123'})
        self.assertRedirects(response, reverse('cart:detail'))

        paid = SimpleNamespace(payment_status='paid', payment_intent='pi_late')
        with patch('orders.payments.stripe.checkout.Session.retrieve', return_value=paid):
            response = self.client.get(reverse('orders:success'), {'session_id': 'cs_test_123'})
        self.assertContains(response, 'Thank you for your order')
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)

    def test_cancelled_paid_order_stays_cancelled(self):
        self.pay()
        order = Order.objects.get()
        order.status = Order.Status.CANCELLED  # the owner cancelled / refunded it
        order.save(update_fields=['status'])

        paid = SimpleNamespace(payment_status='paid', payment_intent='pi_123')
        with patch('orders.payments.stripe.checkout.Session.retrieve', return_value=paid):
            response = self.client.get(reverse('orders:success'), {'session_id': 'cs_test_123'})
        self.assertRedirects(response, reverse('cart:detail'))
        self.send_webhook(self.completed_event())  # a late Stripe retry

        order.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertEqual(self.variant.stock, 3)  # not taken a second time

    def test_oversold_order_is_flagged_and_cancelling_it_adds_no_phantom_stock(self):
        self.add_to_cart(2)
        self.checkout()
        order = Order.objects.get()
        self.variant.stock = 1  # someone else bought the rest while we were paying
        self.variant.save()

        order = mark_order_paid(order.pk)
        self.assertTrue(order.oversold)
        self.assertEqual(order.items.get().short_quantity, 1)

        staff = User.objects.create_superuser('boss', 'boss@example.com', 'x-Pass-2026')
        self.client.force_login(staff)
        self.client.post(reverse('admin:orders_order_changelist'), {
            'form-TOTAL_FORMS': '1', 'form-INITIAL_FORMS': '1', 'form-0-id': order.pk,
            'form-0-status': Order.Status.CANCELLED, '_save': 'Save',
        })
        order.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.assertFalse(order.oversold)
        self.assertEqual(self.variant.stock, 1)  # only the piece that was really taken

    def test_normal_order_is_not_flagged(self):
        self.pay()
        self.assertFalse(Order.objects.get().oversold)

    # ---------- webhook ----------
    def send_webhook(self, event, secret=WEBHOOK_SECRET):
        """Sign the event like Stripe does: HMAC-SHA256 of "timestamp.body"."""
        body = json.dumps(event)
        timestamp = int(time.time())
        signature = hmac.new(secret.encode(), f'{timestamp}.{body}'.encode(), hashlib.sha256).hexdigest()
        return self.client.post(reverse('stripe_webhook'), body, content_type='application/json',
                                HTTP_STRIPE_SIGNATURE=f't={timestamp},v1={signature}')

    def completed_event(self):
        return {'id': 'evt_1', 'object': 'event', 'type': 'checkout.session.completed',
                'data': {'object': {'id': 'cs_test_123', 'object': 'checkout.session',
                                    'payment_status': 'paid', 'payment_intent': 'pi_9'}}}

    def test_webhook_marks_order_paid(self):
        self.add_to_cart()
        self.checkout()
        self.assertEqual(self.send_webhook(self.completed_event()).status_code, 200)
        self.assertEqual(Order.objects.get().status, Order.Status.PAID)

    def test_webhook_with_bad_signature_is_refused(self):
        self.add_to_cart()
        self.checkout()
        self.assertEqual(self.send_webhook(self.completed_event(), secret='whsec_wrong').status_code, 400)
        self.assertEqual(Order.objects.get().status, Order.Status.PENDING)

    # ---------- a second checkout with the same cart ----------
    def test_new_checkout_closes_the_older_stripe_page(self):
        self.add_to_cart()
        self.checkout()
        first = Order.objects.get()
        with patch('orders.payments.stripe.checkout.Session.expire') as expire:
            self.checkout()
        expire.assert_called_once()
        first.refresh_from_db()
        self.assertEqual(first.status, Order.Status.CANCELLED)
        self.assertEqual(Order.objects.filter(status=Order.Status.PENDING).count(), 1)

    def test_second_checkout_shows_the_order_if_it_was_already_paid(self):
        import stripe as stripe_sdk
        self.add_to_cart()
        self.checkout()
        order = Order.objects.get()
        success = f"{reverse('orders:success')}?session_id={order.stripe_session_id}"

        # Stripe has the money, but we haven't heard about it yet
        paid = SimpleNamespace(payment_status='paid', payment_intent='pi_1')
        with patch('orders.payments.stripe.checkout.Session.expire',
                   side_effect=stripe_sdk.InvalidRequestError('Already complete', 'id')), \
             patch('orders.payments.stripe.checkout.Session.retrieve', return_value=paid):
            response, create = self.checkout()
        self.assertRedirects(response, success, fetch_redirect_response=False)
        create.assert_not_called()

        # The webhook told us, but this browser never came back to the success page
        self.send_webhook(self.completed_event())
        response = self.client.get(reverse('orders:checkout'))
        self.assertRedirects(response, success, fetch_redirect_response=False)
        self.assertEqual(Order.objects.count(), 1)

    # ---------- order history ----------
    def test_history_shows_paid_orders_only_and_only_mine(self):
        self.pay()
        self.add_to_cart()
        self.checkout()  # a second order, never paid
        response = self.client.get(reverse('orders:list'))
        self.assertEqual(len(response.context['orders']), 1)
        paid = Order.objects.get(status=Order.Status.PAID)
        self.assertContains(self.client.get(paid.get_absolute_url()), 'Atlas Tee')

        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        self.client.force_login(other)
        self.assertEqual(self.client.get(paid.get_absolute_url()).status_code, 404)

    def test_old_orders_keep_the_old_price(self):
        self.pay()
        self.product.price = Decimal('999')
        self.product.save()
        self.assertEqual(Order.objects.get().items.get().line_total, Decimal('498'))

    def test_verified_buyer_badge(self):
        self.pay()
        Review.objects.create(product=self.product, user=self.user, rating=5, body='Great')
        self.assertContains(self.client.get(self.product.get_absolute_url()), 'Verified buyer')

    def test_to_cents(self):
        self.assertEqual(to_cents(Decimal('249.00')), 24900)
        self.assertEqual(to_cents(Decimal('0.10')), 10)

    def test_admin_status_change_updates_stock_and_paid_at(self):
        self.add_to_cart(2)
        self.checkout()
        order = Order.objects.get()
        staff = User.objects.create_superuser('boss', 'boss@example.com', 'x-Pass-2026')
        self.client.force_login(staff)

        # Changing pending -> paid in admin deducts stock and sets paid_at
        response = self.client.post(reverse('admin:orders_order_change', args=[order.pk]), {
            'status': Order.Status.PAID,
            'full_name': order.full_name,
            'phone': order.phone,
            'address': order.address,
            'city': order.city,
            'postal_code': order.postal_code,
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '1',
            'items-MIN_NUM_FORMS': '0',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-id': str(order.items.get().pk),
            'items-0-order': str(order.pk),
        })
        self.assertEqual(response.status_code, 302)
        order.refresh_from_db()
        self.variant.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.assertIsNotNone(order.paid_at)
        self.assertEqual(self.variant.stock, 3)

        # Changing paid -> cancelled in admin restores stock
        response = self.client.post(reverse('admin:orders_order_change', args=[order.pk]), {
            'status': Order.Status.CANCELLED,
            'full_name': order.full_name,
            'phone': order.phone,
            'address': order.address,
            'city': order.city,
            'postal_code': order.postal_code,
            'items-TOTAL_FORMS': '1',
            'items-INITIAL_FORMS': '1',
            'items-MIN_NUM_FORMS': '0',
            'items-MAX_NUM_FORMS': '1000',
            'items-0-id': str(order.items.get().pk),
            'items-0-order': str(order.pk),
        })
        self.assertEqual(response.status_code, 302)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 5)
