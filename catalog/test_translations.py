"""Tests for step 9: interface texts and product content in English, French and Arabic."""
from decimal import Decimal
from io import StringIO

from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from .models import Category, Product


class InterfaceTranslationTests(TestCase):
    def tearDown(self):
        translation.deactivate()

    def test_simple_texts(self):
        with translation.override('fr'):
            self.assertEqual(translation.gettext('Add to cart'), 'Ajouter au panier')
        with translation.override('ar'):
            self.assertEqual(translation.gettext('Add to cart'), 'أضف إلى السلة')

    def test_plurals(self):
        with translation.override('fr'):
            self.assertEqual(translation.ngettext('%(n)s item', '%(n)s items', 1) % {'n': 1}, '1 article')
            self.assertEqual(translation.ngettext('%(n)s item', '%(n)s items', 3) % {'n': 3}, '3 articles')
        with translation.override('ar'):
            # Arabic has a special "two" form
            self.assertEqual(translation.ngettext('%(n)s item', '%(n)s items', 2) % {'n': 2}, 'منتجان')

    def test_pages_are_translated(self):
        fr = self.client.get('/fr/')
        self.assertContains(fr, 'Découvrir la collection')
        self.assertContains(fr, 'lang="fr"')
        ar = self.client.get('/ar/')
        self.assertContains(ar, 'تسوّق المجموعة')
        self.assertContains(ar, 'dir="rtl"')

    def test_theme_button_is_in_the_header_and_translated(self):
        response = self.client.get('/fr/')
        self.assertContains(response, 'data-theme-toggle')
        self.assertContains(response, 'Thème : sombre')
        # The theme is set in <head>, before the page is drawn (no white flash)
        self.assertContains(response, "localStorage.getItem('aw-theme')")
        self.assertContains(self.client.get('/ar/'), 'المظهر: داكن')

    def test_blocktranslate_with_variable(self):
        response = self.client.get('/fr/shop/?q=zzz')
        self.assertContains(response, 'Résultats pour « zzz »')


class LanguageButtonTests(TestCase):
    def switch(self, language, page, **headers):
        return self.client.post(reverse('set_language'), {'language': language, 'next': page}, headers=headers)

    def test_switching_works_again_after_pressing_back(self):
        # The cookie says French after the first click, but the page is English again
        self.assertEqual(self.switch('fr', '/en/shop/?q=tee').url, '/fr/shop/?q=tee')
        self.assertEqual(self.switch('fr', '/en/shop/?q=tee').url, '/fr/shop/?q=tee')
        self.assertEqual(self.switch('ar', '/en/shop/').url, '/ar/shop/')

    def test_french_browser_on_an_english_page(self):
        for language in ['fr', 'ar']:
            self.client.cookies.clear()
            response = self.switch(language, '/en/shop/', accept_language='fr-FR,fr;q=0.9')
            self.assertEqual(response.url, f'/{language}/shop/')

    def test_never_redirects_to_another_site(self):
        self.assertEqual(self.switch('fr', 'https://evil.example/en/').url, '/')


class ContentTranslationTests(TestCase):
    def setUp(self):
        call_command('seed_catalog', stdout=StringIO())
        self.product = Product.objects.create(
            name_en='Ourika Wind Jacket', category=Category.objects.get(name_en='Jackets'),
            price=Decimal('549'), description_en='A windproof shell.',
        )
        call_command('translate_catalog', stdout=StringIO())

    def test_product_name_follows_the_language(self):
        self.product.refresh_from_db()
        with translation.override('fr'):
            self.assertEqual(self.product.name, 'Coupe-vent Ourika')
        with translation.override('ar'):
            self.assertEqual(self.product.name, 'سترة أوريكا الواقية من الرياح')
        with translation.override('en'):
            self.assertEqual(self.product.name, 'Ourika Wind Jacket')

    def test_missing_translation_falls_back_to_english(self):
        Product.objects.create(name_en='Test Socks', category=self.product.category, price=Decimal('50'))
        with translation.override('fr'):
            self.assertEqual(Product.objects.get(name_en='Test Socks').name, 'Test Socks')

    def test_translate_catalog_never_overwrites(self):
        Product.objects.filter(pk=self.product.pk).update(name_fr='Ma veste')
        call_command('translate_catalog', stdout=StringIO())
        self.assertEqual(Product.objects.get(pk=self.product.pk).name_fr, 'Ma veste')

    def test_search_works_in_any_language(self):
        # French word, searched on the English page
        self.assertContains(self.client.get('/en/shop/', {'q': 'coupe-vent'}), 'Ourika Wind Jacket')

    def test_product_page_in_arabic(self):
        response = self.client.get(f'/ar/product/{self.product.slug}/')
        self.assertContains(response, 'سترة أوريكا الواقية من الرياح')

    def test_sort_by_name_uses_english_fallback_when_translation_missing(self):
        # In French: "Coupe-vent Ourika" (C) vs untranslated "Beta Tee" (falls back to B)
        Product.objects.create(name_en='Beta Tee', category=self.product.category, price=Decimal('100'))
        Product.objects.create(name_en='Zulu Cap', category=self.product.category, price=Decimal('100'))
        response = self.client.get('/fr/shop/', {'sort': 'name'})
        names = [p.name for p in response.context['products']]
        self.assertEqual(names, ['Beta Tee', 'Coupe-vent Ourika', 'Zulu Cap'])
