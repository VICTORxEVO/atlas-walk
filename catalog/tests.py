"""
Automated tests: code that checks our code.
Run them with:   python manage.py test

Each test starts with an EMPTY temporary database, so tests never touch
your real data.
"""
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.db import IntegrityError
from django.test import TestCase
from django.urls import reverse

from .models import Category, Color, Product, ProductVariant, Size


class CatalogTestData(TestCase):
    """Shared starting data for the tests below."""

    @classmethod
    def setUpTestData(cls):
        cls.category = Category.objects.create(name='Running T-Shirts')
        cls.size_m = Size.objects.create(name='M', order=1)
        cls.size_l = Size.objects.create(name='L', order=2)
        cls.olive = Color.objects.create(name='Olive', hex_code='#556B2F')
        cls.product = Product.objects.create(
            category=cls.category, name='Trail Tee', price=Decimal('249.00'),
        )


class ProductModelTests(CatalogTestData):
    def test_slugs_are_created_automatically(self):
        self.assertEqual(self.category.slug, 'running-t-shirts')
        self.assertEqual(self.product.slug, 'trail-tee')

    def test_duplicate_names_get_unique_slugs(self):
        twin = Product.objects.create(category=self.category, name='Trail Tee', price=1)
        self.assertEqual(twin.slug, 'trail-tee-2')

    def test_stock_is_the_sum_of_variants(self):
        self.assertFalse(self.product.in_stock)
        ProductVariant.objects.create(product=self.product, size=self.size_m, color=self.olive, stock=3)
        ProductVariant.objects.create(product=self.product, size=self.size_l, color=self.olive, stock=4)
        self.assertEqual(self.product.total_stock, 7)
        self.assertTrue(self.product.in_stock)

    def test_same_size_and_color_twice_is_refused(self):
        ProductVariant.objects.create(product=self.product, size=self.size_m, color=self.olive)
        with self.assertRaises(IntegrityError):
            ProductVariant.objects.create(product=self.product, size=self.size_m, color=self.olive)

    def test_active_filter_hides_inactive_products(self):
        Product.objects.create(category=self.category, name='Hidden', price=1, is_active=False)
        names = list(Product.objects.active().values_list('name', flat=True))
        self.assertEqual(names, ['Trail Tee'])


class ProductPageTests(CatalogTestData):
    def test_product_page_shows_the_product(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Trail Tee')
        self.assertContains(response, '249.00 MAD')

    def test_inactive_product_page_is_404(self):
        self.product.is_active = False
        self.product.save()
        response = self.client.get(self.product.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_urls_have_a_language_prefix(self):
        with self.settings(LANGUAGE_CODE='en'):
            self.assertTrue(reverse('catalog:product_detail', args=['x']).startswith('/en/'))


class AdminTests(CatalogTestData):
    def setUp(self):
        admin = get_user_model().objects.create_superuser('admin', 'admin@example.com', 'test-pass-123')
        self.client.force_login(admin)

    def test_admin_pages_load(self):
        for url in [
            reverse('admin:catalog_product_changelist'),
            reverse('admin:catalog_product_add'),
            reverse('admin:catalog_product_change', args=[self.product.pk]),
            reverse('admin:catalog_category_changelist'),
            reverse('admin:catalog_color_changelist'),
            reverse('admin:catalog_size_changelist'),
        ]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)


class SeedCommandTests(TestCase):
    def test_seed_can_run_twice_without_duplicates(self):
        quiet = StringIO()  # catch the printed output so it doesn't clutter the test log
        call_command('seed_catalog', stdout=quiet)
        call_command('seed_catalog', stdout=quiet)
        self.assertEqual(Size.objects.count(), 4)
        self.assertEqual(Category.objects.count(), 6)
        self.assertEqual(Color.objects.count(), 7)
