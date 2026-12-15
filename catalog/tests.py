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
from django.utils import translation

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

    def setUp(self):
        # Start every test in English, so a test that visits /ar/
        # can't change the language for the tests after it
        translation.activate('en')
        self.addCleanup(translation.deactivate)


class ProductModelTests(CatalogTestData):
    def test_slugs_are_created_automatically(self):
        self.assertEqual(self.category.slug, 'running-t-shirts')
        self.assertEqual(self.product.slug, 'trail-tee')

    def test_duplicate_names_get_unique_slugs(self):
        twin = Product.objects.create(category=self.category, name='Trail Tee', price=1)
        self.assertEqual(twin.slug, 'trail-tee-2')

    def test_category_non_latin_and_colliding_names_get_valid_unique_slugs(self):
        ar_first = Category.objects.create(name='السترات')
        ar_second = Category.objects.create(name='الأحذية')
        self.assertEqual(ar_first.slug, 'category')
        self.assertEqual(ar_second.slug, 'category-2')

        c1 = Category.objects.create(name='Tops!')
        c2 = Category.objects.create(name='Tops?')
        self.assertEqual((c1.slug, c2.slug), ('tops', 'tops-2'))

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

    def test_color_hex_code_rejects_invalid_css_values(self):
        from django.core.exceptions import ValidationError
        bad = Color(name='Bad', hex_code='red;x')
        with self.assertRaises(ValidationError):
            bad.full_clean()
        Color(name='Good', hex_code='#1A2b3C').full_clean()


class ProductPageTests(CatalogTestData):
    def test_product_page_shows_the_product(self):
        response = self.client.get(self.product.get_absolute_url())
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Trail Tee')
        self.assertContains(response, '249.00 MAD')

    def test_no_template_comments_leak_into_pages(self):
        # A {# ... #} comment written over several lines is shown as text by Django
        for url in [reverse('catalog:home'), reverse('catalog:product_list'),
                    self.product.get_absolute_url(), reverse('cart:detail')]:
            with self.subTest(url=url):
                self.assertNotContains(self.client.get(url), '{#')

    def test_inactive_product_page_is_404(self):
        self.product.is_active = False
        self.product.save()
        response = self.client.get(self.product.get_absolute_url())
        self.assertEqual(response.status_code, 404)

    def test_home_page_shows_featured_products(self):
        Product.objects.create(category=self.category, name='Star Jacket', price=500, is_featured=True)
        response = self.client.get(reverse('catalog:home'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'Star Jacket')
        self.assertNotContains(response, 'Trail Tee')  # not featured

    def test_shop_page_lists_products_and_filters_by_category(self):
        other = Category.objects.create(name='Jackets')
        Product.objects.create(category=other, name='Wind Jacket', price=500)

        response = self.client.get(reverse('catalog:product_list'))
        self.assertContains(response, 'Trail Tee')
        self.assertContains(response, 'Wind Jacket')

        response = self.client.get(reverse('catalog:product_list_by_category', args=['jackets']))
        self.assertContains(response, 'Wind Jacket')
        self.assertNotContains(response, 'Trail Tee')

    def test_unknown_category_is_404(self):
        response = self.client.get(reverse('catalog:product_list_by_category', args=['nope']))
        self.assertEqual(response.status_code, 404)

    def test_shop_page_is_paginated(self):
        for i in range(13):
            Product.objects.create(category=self.category, name=f'Tee {i}', price=1)
        response = self.client.get(reverse('catalog:product_list'))
        self.assertEqual(len(response.context['products']), 12)
        response = self.client.get(reverse('catalog:product_list') + '?page=2')
        self.assertEqual(len(response.context['products']), 2)  # 14 products in total

    def test_product_page_sends_variant_data_to_javascript(self):
        ProductVariant.objects.create(product=self.product, size=self.size_m, color=self.olive, stock=5)
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, 'id="variant-data"')
        self.assertContains(response, '"stock": 5')

    def test_arabic_page_is_right_to_left(self):
        response = self.client.get('/ar/')
        self.assertContains(response, 'dir="rtl"')

    def test_urls_have_a_language_prefix(self):
        with self.settings(LANGUAGE_CODE='en'):
            self.assertTrue(reverse('catalog:product_detail', args=['x']).startswith('/en/'))


class SearchAndFilterTests(CatalogTestData):
    """Step 4: search, filters (size, color, price) and sorting."""

    @classmethod
    def setUpTestData(cls):
        super().setUpTestData()
        cls.black = Color.objects.create(name='Black', hex_code='#000000')
        jackets = Category.objects.create(name='Jackets')
        cls.jacket = Product.objects.create(
            category=jackets, name='Wind Jacket', price=Decimal('549.00'),
            description='Light shell for windy trails.',
        )
        # Trail Tee: M Olive in stock, L Olive sold out
        ProductVariant.objects.create(product=cls.product, size=cls.size_m, color=cls.olive, stock=4)
        ProductVariant.objects.create(product=cls.product, size=cls.size_l, color=cls.olive, stock=0)
        # Wind Jacket: L Black in stock, M Olive in stock
        ProductVariant.objects.create(product=cls.jacket, size=cls.size_l, color=cls.black, stock=2)
        ProductVariant.objects.create(product=cls.jacket, size=cls.size_m, color=cls.olive, stock=1)

    def names(self, **params):
        """Visit the shop with these URL parameters and return the product names shown."""
        response = self.client.get(reverse('catalog:product_list'), params)
        self.assertEqual(response.status_code, 200)
        return sorted(p.name for p in response.context['products'])

    def test_search_by_name_description_or_category(self):
        self.assertEqual(self.names(q='tee'), ['Trail Tee'])
        self.assertEqual(self.names(q='WINDY'), ['Wind Jacket'])     # description, any case
        self.assertEqual(self.names(q='jackets'), ['Wind Jacket'])   # category name
        self.assertEqual(self.names(q='nothing-like-this'), [])

    def test_price_range(self):
        self.assertEqual(self.names(min_price=300), ['Wind Jacket'])
        self.assertEqual(self.names(max_price=300), ['Trail Tee'])
        # Swapped min/max are fixed automatically
        self.assertEqual(self.names(min_price=600, max_price=500), ['Wind Jacket'])

    def test_size_filter_ignores_sold_out_sizes(self):
        self.assertEqual(self.names(size=self.size_m.pk), ['Trail Tee', 'Wind Jacket'])
        # Trail Tee's L is sold out, so only the jacket matches
        self.assertEqual(self.names(size=self.size_l.pk), ['Wind Jacket'])

    def test_size_and_color_must_be_the_same_variant(self):
        # The jacket has L (in black) and Olive (in M), but no "L + Olive"
        self.assertEqual(self.names(size=self.size_l.pk, color=self.olive.pk), [])
        self.assertEqual(self.names(size=self.size_l.pk, color=self.black.pk), ['Wind Jacket'])

    def test_several_sizes_do_not_duplicate_products(self):
        response = self.client.get(reverse('catalog:product_list'), {'size': [self.size_m.pk, self.size_l.pk]})
        names = [p.name for p in response.context['products']]
        self.assertEqual(sorted(names), ['Trail Tee', 'Wind Jacket'])  # each only once

    def test_sorting_by_price(self):
        response = self.client.get(reverse('catalog:product_list'), {'sort': '-price'})
        self.assertEqual([p.name for p in response.context['products']], ['Wind Jacket', 'Trail Tee'])
        response = self.client.get(reverse('catalog:product_list'), {'sort': 'price'})
        self.assertEqual([p.name for p in response.context['products']], ['Trail Tee', 'Wind Jacket'])

    def test_bad_values_are_ignored_not_crashing(self):
        # Nonsense in the URL: the page still works and shows everything
        self.assertEqual(
            self.names(min_price='abc', sort='hack', q='x' * 500),
            ['Trail Tee', 'Wind Jacket'],
        )

    def test_price_slider_goes_by_10_up_to_the_most_expensive_product(self):
        # Most expensive product is 549 MAD -> slider ends at 550
        response = self.client.get(reverse('catalog:product_list'), {'min_price': 250})
        self.assertEqual(response.context['price_step'], 10)
        self.assertEqual(response.context['price_ceiling'], 550)
        self.assertEqual(response.context['price_low'], 250)
        self.assertEqual(response.context['price_high'], 550)  # no max -> handle at the end
        self.assertContains(response, 'step="10"')
        self.assertContains(response, 'data-filter-form novalidate')

        over = self.client.get(reverse('catalog:product_list'), {'min_price': 9999})
        self.assertEqual(over.context['price_low'], 550)

    def test_filters_combine_with_category_page(self):
        url = reverse('catalog:product_list_by_category', args=['jackets'])
        response = self.client.get(url, {'size': self.size_m.pk})
        self.assertEqual([p.name for p in response.context['products']], ['Wind Jacket'])

    def test_pagination_links_keep_the_filters(self):
        for i in range(13):
            p = Product.objects.create(category=self.category, name=f'Tee {i}', price=100)
            ProductVariant.objects.create(product=p, size=self.size_m, color=self.olive, stock=1)
        response = self.client.get(reverse('catalog:product_list'), {'size': self.size_m.pk})
        self.assertContains(response, f'?size={self.size_m.pk}&amp;page=2')


class AdminTests(CatalogTestData):
    def setUp(self):
        super().setUp()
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
