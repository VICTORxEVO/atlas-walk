"""Tests for the local test payment page (used when DEBUG is on and no Stripe key is set)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Color, Product, ProductVariant, Size

from .models import Order

User = get_user_model()
CARD = {'card_number': '4242 4242 4242 4242', 'expiry': '12/34', 'cvc': '123'}


@override_settings(DEBUG=True, STRIPE_SECRET_KEY='', STRIPE_WEBHOOK_SECRET='')
class LocalPaymentTests(TestCase):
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
        self.client.post(reverse('cart:add'), {'product': self.product.id, 'size': self.variant.size_id,
                                               'color': self.variant.color_id, 'quantity': 2})
        self.address = {'full_name': 'Sara Amrani', 'phone': '0612345678', 'address': '12 Rue Atlas',
                        'city': 'Marrakech', 'postal_code': '40000'}

    def start_order(self):
        response = self.client.post(reverse('orders:checkout'), self.address)
        order = Order.objects.get()
        self.assertRedirects(response, reverse('orders:local_pay', args=[order.pk]),
                             status_code=303, fetch_redirect_response=False)
        return order

    def test_checkout_goes_to_local_test_page(self):
        order = self.start_order()
        self.assertTrue(order.stripe_session_id.startswith('local_'))
        self.assertContains(self.client.get(reverse('orders:local_pay', args=[order.pk])), 'no real money')

    def test_wrong_card_is_declined(self):
        order = self.start_order()
        for bad in [
            {**CARD, 'card_number': '4000 0000 0000 0002'},
            {**CARD, 'expiry': '01/20'},
            {**CARD, 'expiry': '13/34'},
            {**CARD, 'expiry': 'not-a-date'},
        ]:
            response = self.client.post(reverse('orders:local_pay', args=[order.pk]), bad)
            self.assertContains(response, 'Card declined')
            order.refresh_from_db()
            self.assertEqual(order.status, Order.Status.PENDING)

    def test_local_pay_stops_if_stock_ran_out_meanwhile(self):
        order = self.start_order()
        self.variant.stock = 1  # order wants 2
        self.variant.save()
        response = self.client.post(reverse('orders:local_pay', args=[order.pk]), CARD)
        self.assertRedirects(response, reverse('cart:detail'))
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 1)

    def test_local_pay_stops_if_product_is_hidden_and_warns_user(self):
        order = self.start_order()
        self.product.is_active = False
        self.product.save()
        response = self.client.post(reverse('orders:local_pay', args=[order.pk]), CARD, follow=True)
        self.assertRedirects(response, reverse('cart:detail'))
        self.assertContains(response, 'Some items sold out')
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.CANCELLED)

    def test_cancelled_local_order_redirects_to_cart_not_confirming_loop(self):
        order = self.start_order()
        self.client.get(reverse('orders:cancel', args=[order.pk]))
        # Pressing Back to local_pay or opening success URL should go to cart, not hang on "confirming..."
        self.assertRedirects(self.client.get(reverse('orders:local_pay', args=[order.pk])), reverse('cart:detail'))
        self.assertRedirects(
            self.client.get(reverse('orders:success'), {'session_id': order.stripe_session_id}),
            reverse('cart:detail'),
        )

    def test_test_card_pays_and_takes_stock(self):
        order = self.start_order()
        response = self.client.post(reverse('orders:local_pay', args=[order.pk]), CARD)
        self.assertRedirects(response, f"{reverse('orders:success')}?session_id={order.stripe_session_id}",
                             fetch_redirect_response=False)
        self.assertContains(self.client.get(response.url), 'Thank you for your order')
        order.refresh_from_db()
        self.assertEqual(order.status, Order.Status.PAID)
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)
        self.assertNotIn('cart', self.client.session)

    def test_items_added_while_paying_stay_in_the_cart(self):
        order = self.start_order()  # 2 tees in size M
        other = ProductVariant.objects.create(
            product=self.product, size=Size.objects.create(name='L'), color=self.variant.color, stock=5)
        for variant in [other, self.variant]:  # another tab: 1 in L, and 1 more in M
            self.client.post(reverse('cart:add'), {'product': self.product.id, 'size': variant.size_id,
                                                   'color': variant.color_id, 'quantity': 1})
        success = self.client.post(reverse('orders:local_pay', args=[order.pk]), CARD, follow=True)
        left = {str(other.id): 1, str(self.variant.id): 1}
        self.assertEqual(self.client.session['cart'], left)
        self.client.get(success.redirect_chain[-1][0])  # refreshing must not remove more
        self.assertEqual(self.client.session['cart'], left)

    def test_two_tabs_cannot_pay_the_same_cart_twice(self):
        first = self.start_order()
        self.client.post(reverse('orders:checkout'), self.address)  # "Pay" in a second tab
        second = Order.objects.exclude(pk=first.pk).get()

        response = self.client.post(reverse('orders:local_pay', args=[first.pk]), CARD, follow=True)
        self.assertContains(response, 'no longer open')
        self.assertIn('cart', self.client.session)
        self.client.post(reverse('orders:local_pay', args=[second.pk]), CARD, follow=True)

        first.refresh_from_db()
        second.refresh_from_db()
        self.assertEqual((first.status, second.status), (Order.Status.CANCELLED, Order.Status.PAID))
        self.variant.refresh_from_db()
        self.assertEqual(self.variant.stock, 3)  # taken once

    def test_cancelling_the_old_tab_does_not_forget_the_new_order(self):
        first = self.start_order()
        self.client.post(reverse('orders:checkout'), self.address)
        second = Order.objects.exclude(pk=first.pk).get()
        self.client.get(reverse('orders:cancel', args=[first.pk]))
        self.client.post(reverse('orders:local_pay', args=[second.pk]), CARD, follow=True)
        self.assertNotIn('cart', self.client.session)

    def test_cannot_pay_someone_elses_order(self):
        order = self.start_order()
        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        self.client.force_login(other)
        self.assertEqual(self.client.get(reverse('orders:local_pay', args=[order.pk])).status_code, 404)

    @override_settings(DEBUG=False)
    def test_local_page_is_off_in_production(self):
        self.client.post(reverse('orders:checkout'), self.address)  # no key + DEBUG off -> refused
        self.assertFalse(Order.objects.exists())
        self.assertEqual(self.client.get(reverse('orders:local_pay', args=[1])).status_code, 404)
