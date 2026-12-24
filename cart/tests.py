"""Tests for the shopping cart (step 5)."""
from decimal import Decimal

from django.test import TestCase, override_settings
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Color, Product, ProductVariant, Size


@override_settings(FREE_SHIPPING_THRESHOLD=Decimal('500'), SHIPPING_COST=Decimal('30'), CART_MAX_QUANTITY=10)
class CartTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        category = Category.objects.create(name='Tees')
        cls.size_m = Size.objects.create(name='M', order=1)
        cls.size_l = Size.objects.create(name='L', order=2)
        cls.olive = Color.objects.create(name='Olive', hex_code='#556B2F')
        cls.tee = Product.objects.create(category=category, name='Trail Tee', price=Decimal('200.00'))
        cls.tee_m = ProductVariant.objects.create(product=cls.tee, size=cls.size_m, color=cls.olive, stock=5)
        cls.tee_l = ProductVariant.objects.create(product=cls.tee, size=cls.size_l, color=cls.olive, stock=0)

    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)

    # ---------- helpers ----------
    def add(self, variant=None, quantity=1, json=True):
        variant = variant or self.tee_m
        headers = {'Accept': 'application/json'} if json else {}
        return self.client.post(reverse('cart:add'), {
            'product': variant.product_id, 'size': variant.size_id,
            'color': variant.color_id, 'quantity': quantity,
        }, headers=headers)

    def update(self, variant, quantity, step=0):
        return self.client.post(
            reverse('cart:update', args=[variant.id]),
            {'quantity': quantity, 'step': step},
            headers={'Accept': 'application/json'},
        )

    def cart_items(self):
        return self.client.session.get('cart', {})

    # ---------- adding ----------
    def test_add_to_cart_returns_json_and_updates_count(self):
        data = self.add(quantity=2).json()
        self.assertTrue(data['ok'])
        self.assertEqual(data['summary']['count'], 2)
        self.assertEqual(data['item']['name'], 'Trail Tee')
        self.assertEqual(self.cart_items(), {str(self.tee_m.id): 2})

    def test_huge_ids_are_refused_not_a_server_error(self):
        for field in ['product', 'size', 'color']:
            data = {'product': self.tee.id, 'size': self.size_m.id, 'color': self.olive.id,
                    'quantity': 1, field: '9' * 30}
            response = self.client.post(reverse('cart:add'), data, headers={'Accept': 'application/json'})
            self.assertEqual(response.status_code, 400, field)

    def test_adding_twice_adds_up(self):
        self.add(quantity=2)
        self.add(quantity=1)
        self.assertEqual(self.cart_items(), {str(self.tee_m.id): 3})

    def test_cannot_add_more_than_stock(self):
        data = self.add(quantity=8).json()  # only 5 in stock
        self.assertEqual(self.cart_items(), {str(self.tee_m.id): 5})
        self.assertIn('Only 5', data['message'])

    def test_sold_out_variant_is_refused(self):
        response = self.add(self.tee_l)
        self.assertEqual(response.status_code, 400)
        self.assertFalse(response.json()['ok'])
        self.assertEqual(self.cart_items(), {})

    def test_missing_size_is_refused(self):
        response = self.client.post(reverse('cart:add'), {'product': self.tee.id, 'color': self.olive.id},
                                    headers={'Accept': 'application/json'})
        self.assertEqual(response.status_code, 400)

    def test_hidden_product_cannot_be_added(self):
        self.tee.is_active = False
        self.tee.save()
        self.assertEqual(self.add().status_code, 400)

    def test_add_without_javascript_redirects_to_cart(self):
        response = self.add(json=False)
        self.assertRedirects(response, reverse('cart:detail'))

    def test_get_request_cannot_change_the_cart(self):
        response = self.client.get(reverse('cart:add'))
        self.assertEqual(response.status_code, 405)  # "method not allowed"

    # ---------- updating / removing ----------
    def test_update_quantity_and_step_buttons(self):
        self.add(quantity=1)
        self.assertEqual(self.update(self.tee_m, 3).json()['quantity'], 3)
        self.assertEqual(self.update(self.tee_m, 3, step=1).json()['quantity'], 4)   # "+" button
        self.assertEqual(self.update(self.tee_m, 4, step=-1).json()['quantity'], 3)  # "−" button

    def test_update_to_zero_removes_the_item(self):
        self.add()
        data = self.update(self.tee_m, 0).json()
        self.assertEqual(data['quantity'], 0)
        self.assertTrue(data['summary']['is_empty'])
        self.assertEqual(self.cart_items(), {})

    def test_remove(self):
        self.add()
        response = self.client.post(reverse('cart:remove', args=[self.tee_m.id]), headers={'Accept': 'application/json'})
        self.assertTrue(response.json()['summary']['is_empty'])

    # ---------- totals ----------
    def test_shipping_is_charged_below_500_and_free_above(self):
        summary = self.add(quantity=2).json()['summary']           # 400 MAD
        self.assertEqual(summary['subtotal'], '400.00 MAD')
        self.assertEqual(summary['shipping'], '30.00 MAD')
        self.assertEqual(summary['total'], '430.00 MAD')
        self.assertEqual(summary['free_shipping_remaining'], '100.00 MAD')
        self.assertEqual(summary['free_shipping_progress'], 80)

        summary = self.add(quantity=1).json()['summary']           # 600 MAD
        self.assertEqual(summary['shipping'], 'Free')
        self.assertEqual(summary['total'], '600.00 MAD')
        self.assertTrue(summary['is_free_shipping'])

    def test_price_comes_from_the_database_not_the_session(self):
        self.add()
        self.tee.price = Decimal('150.00')
        self.tee.save()
        response = self.client.get(reverse('cart:detail'))
        self.assertEqual(response.context['cart'].subtotal, Decimal('150.00'))

    # ---------- the page ----------
    def test_cart_page_shows_items(self):
        self.add(quantity=2)
        response = self.client.get(reverse('cart:detail'))
        self.assertContains(response, 'Trail Tee')
        self.assertContains(response, '400.00 MAD')
        # Default implicit submit button (step=0) must appear before the "−" button
        html = response.content.decode()
        self.assertLess(html.index('value="0"'), html.index('value="-1"'))

    def test_empty_cart_page(self):
        response = self.client.get(reverse('cart:detail'))
        self.assertContains(response, 'Your cart is empty')

    def test_deleted_variant_disappears_from_cart(self):
        self.add()
        self.tee_m.delete()
        response = self.client.get(reverse('cart:detail'))
        self.assertEqual(response.context['lines'], [])
        self.assertEqual(self.cart_items(), {})

    def test_header_badge_shows_count(self):
        self.add(quantity=3)
        response = self.client.get(reverse('catalog:home'))
        self.assertEqual(response.context['cart_count'], 3)

    def test_just_browsing_does_not_create_a_session(self):
        self.client.get(reverse('catalog:home'))
        self.assertNotIn('sessionid', self.client.cookies)

    def test_per_order_limit_shows_order_cap_not_stock_limit(self):
        abundant = ProductVariant.objects.create(
            product=self.tee, size=Size.objects.create(name='XL', order=3),
            color=self.olive, stock=50,
        )
        first = self.add(abundant, quantity=10).json()
        self.assertTrue(first['ok'])

        # Adding more at the 10-item cap explains the per-order limit, not stock
        extra = self.add(abundant, quantity=1).json()
        self.assertFalse(extra['ok'])
        self.assertIn('Maximum 10', extra['message'])

        # Clicking "+" on the cart page at 10 also reports the per-order cap (not "Only 50 left")
        updated = self.update(abundant, 10, step=1).json()
        self.assertEqual(updated['quantity'], 10)
        self.assertEqual(updated['max_quantity'], 10)
        self.assertIn('Maximum 10', updated['message'])
        self.assertNotIn('50', updated['message'])

    def test_header_badge_clears_when_product_is_hidden(self):
        self.add(quantity=3)
        self.tee.is_active = False
        self.tee.save()
        response = self.client.get(reverse('catalog:home'))
        self.assertEqual(response.context['cart_count'], 0)

    def test_free_shipping_bar_has_is_free_class_on_load(self):
        self.add(quantity=3)  # 600 MAD >= 500 MAD threshold
        response = self.client.get(reverse('cart:detail'))
        self.assertContains(response, 'class="free-ship is-free"')

    def test_update_hidden_product_removes_it_cleanly(self):
        self.add(quantity=2)
        self.tee.is_active = False
        self.tee.save()
        data = self.update(self.tee_m, 3).json()
        self.assertEqual(data['quantity'], 0)
        self.assertEqual(data['max_quantity'], 0)
        self.assertTrue(data['summary']['is_empty'])
        self.assertEqual(self.cart_items(), {})

    def test_shipping_is_zero_if_only_item_was_hidden_before_lines_read(self):
        from types import SimpleNamespace
        from .cart import Cart
        self.add(quantity=1)
        self.tee.is_active = False
        self.tee.save()
        cart = Cart(SimpleNamespace(session=self.client.session))
        self.assertEqual(cart.shipping, Decimal('0'))

    def test_typing_over_max_quantity_clamps_instead_of_generic_error(self):
        abundant = ProductVariant.objects.create(
            product=self.tee, size=Size.objects.create(name='XL', order=3),
            color=self.olive, stock=50,
        )
        # On add: quantity > 10 explains the per-order limit, not "choose a size and a color"
        over_add = self.add(abundant, quantity=15)
        self.assertEqual(over_add.status_code, 400)
        self.assertIn('Maximum 10', over_add.json()['message'])

        # On cart update: typing 15 clamps to 10 with the per-order cap message
        self.add(abundant, quantity=2)
        over_update = self.update(abundant, 15).json()
        self.assertTrue(over_update['ok'])
        self.assertEqual(over_update['quantity'], 10)
        self.assertIn('Maximum 10', over_update['message'])
