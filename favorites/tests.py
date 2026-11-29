"""Tests for favorites (step 7)."""
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Product

from .models import Favorite

User = get_user_model()
JSON = {'HTTP_ACCEPT': 'application/json'}


class FavoriteTests(TestCase):
    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)
        category = Category.objects.create(name='Tees')
        self.product = Product.objects.create(category=category, name='Tee', price=Decimal('100'))
        self.user = User.objects.create_user('sara@example.com', 'sara@example.com', 'x-Pass-2026', first_name='Sara')
        self.url = reverse('favorites:toggle', args=[self.product.id])

    def test_toggle_saves_then_removes(self):
        self.client.force_login(self.user)
        data = self.client.post(self.url, **JSON).json()
        self.assertTrue(data['saved'])
        self.assertEqual(data['count_text'], '1 saved product')
        self.assertTrue(Favorite.objects.filter(user=self.user, product=self.product).exists())

        data = self.client.post(self.url, **JSON).json()
        self.assertFalse(data['saved'])
        self.assertFalse(Favorite.objects.exists())

    def test_guest_is_asked_to_sign_in(self):
        response = self.client.post(self.url, **JSON)
        self.assertEqual(response.status_code, 401)
        self.assertIn(reverse('accounts:login'), response.json()['login_url'])
        # Without JavaScript: redirected to the login page, then back to the product
        response = self.client.post(self.url, {'next': '/en/shop/'})
        self.assertRedirects(response, reverse('accounts:login') + '?next=/en/shop/', fetch_redirect_response=False)
        self.assertFalse(Favorite.objects.exists())

    def test_without_javascript_goes_back_but_never_to_other_sites(self):
        self.client.force_login(self.user)
        response = self.client.post(self.url, {'next': '/en/shop/'})
        self.assertRedirects(response, '/en/shop/', fetch_redirect_response=False)
        response = self.client.post(self.url, {'next': 'https://evil.example.com/'})
        self.assertRedirects(response, self.product.get_absolute_url(), fetch_redirect_response=False)

    def test_needs_post(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(self.url).status_code, 405)

    def test_hidden_product_cannot_be_saved(self):
        self.product.is_active = False
        self.product.save()
        self.client.force_login(self.user)
        self.assertEqual(self.client.post(self.url, **JSON).status_code, 404)

    def test_favorites_page_and_filled_heart(self):
        Favorite.objects.create(user=self.user, product=self.product)
        self.client.force_login(self.user)
        response = self.client.get(reverse('favorites:list'))
        self.assertContains(response, 'Tee')
        self.assertContains(response, 'aria-pressed="true"')

    def test_favorites_page_requires_login(self):
        response = self.client.get(reverse('favorites:list'))
        self.assertRedirects(response, reverse('accounts:login') + '?next=' + reverse('favorites:list'))

    def test_users_only_see_their_own_favorites(self):
        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        Favorite.objects.create(user=other, product=self.product)
        self.client.force_login(self.user)
        self.assertContains(self.client.get(reverse('favorites:list')), 'No favorites yet')

    def test_toggle_count_ignores_hidden_products(self):
        hidden = Product.objects.create(
            category=self.product.category, name='Hidden Tee', price=Decimal('90'), is_active=False,
        )
        Favorite.objects.create(user=self.user, product=hidden)
        Favorite.objects.create(user=self.user, product=self.product)
        self.client.force_login(self.user)

        data = self.client.post(self.url, **JSON).json()
        self.assertFalse(data['saved'])
        self.assertEqual(data['count_text'], '0 saved products')
