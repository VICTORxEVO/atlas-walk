"""
python manage.py seed_products

Creates sample products (named after Moroccan places) with sizes, colors and
stock, so the store pages have something to show while we build them.
Safe to run many times: existing products (same name) are skipped.
Photos are added separately.
"""
import random
from decimal import Decimal

from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import translation

from catalog.models import Category, Color, Product, ProductVariant, Size

# (name, category, price, colors, featured, description)
PRODUCTS = [
    ('Toubkal Trail Tee', 'Running T-Shirts', '249', ['Olive', 'Black', 'Sand'], True,
     'A light, quick-dry tee named after the highest peak in North Africa. '
     'Breathable mesh panels keep you cool on long climbs.'),
    ('Merzouga Light Tee', 'Running T-Shirts', '199', ['White', 'Sand'], False,
     'Ultra-light fabric for hot days and desert-like heat. Soft, flat seams, no chafing.'),
    ('Essaouira Breeze Tee', 'Running T-Shirts', '219', ['Navy', 'White', 'Stone Gray'], False,
     'Windy coast, easy pace. A relaxed fit tee with reflective details for early runs.'),
    ('Ifrane Running Shorts', 'Running Shorts', '229', ['Black', 'Navy'], True,
     '5-inch shorts with a built-in liner and a zip pocket for your keys.'),
    ('Akchour Trail Shorts', 'Running Shorts', '259', ['Olive', 'Black'], False,
     'Tough, stretchy shorts made for rocky trails and river crossings.'),
    ('Atlas Thermal Tights', 'Tights & Pants', '349', ['Black'], False,
     'Brushed inside for warmth on cold mountain mornings. Ankle zips for easy on and off.'),
    ('Agafay Track Pants', 'Tights & Pants', '379', ['Stone Gray', 'Black', 'Olive'], True,
     'Tapered pants for walks and warm-ups. Light, packable and quiet when you move.'),
    ('Ourika Wind Jacket', 'Jackets', '549', ['Olive', 'Navy'], True,
     'A windproof shell that packs into its own pocket. Made for valley winds.'),
    ('Oukaimeden Rain Shell', 'Jackets', '699', ['Black', 'Atlas Red'], False,
     'Waterproof and breathable, with taped seams and an adjustable hood for mountain weather.'),
    ('Chefchaouen Hoodie', 'Hoodies & Layers', '399', ['Navy', 'Stone Gray'], True,
     'A soft cotton-blend hoodie for recovery days and city walks.'),
    ('Imlil Fleece Layer', 'Hoodies & Layers', '449', ['Sand', 'Olive'], False,
     'Warm grid fleece that traps heat but lets sweat escape. The perfect mid-layer.'),
    ('Atlas Running Cap', 'Accessories', '149', ['Black', 'Olive', 'White'], False,
     'Light cap with a sweatband and a curved peak against the sun.'),
]


class Command(BaseCommand):
    help = 'Create sample products for development.'

    # Sample data is written in English (the *_en columns), whatever language is active
    @translation.override('en')
    def handle(self, *args, **options):
        # Make sure categories, sizes and colors exist first
        call_command('seed_catalog', stdout=self.stdout)
        sizes = list(Size.objects.all())
        rng = random.Random(42)  # fixed seed -> the same stock numbers every time

        for name, category_name, price, color_names, featured, description in PRODUCTS:
            if Product.objects.filter(name=name).exists():
                self.stdout.write(f'  Product   {name:<24} already exists')
                continue
            product = Product.objects.create(
                name=name,
                category=Category.objects.get(name=category_name),
                price=Decimal(price),
                is_featured=featured,
                description=description,
            )
            for color in Color.objects.filter(name__in=color_names):
                for size in sizes:
                    # Some variants are sold out (0), so we can see how that looks
                    stock = rng.choice([0, 3, 5, 8, 12, 20])
                    ProductVariant.objects.create(product=product, size=size, color=color, stock=stock)
            self.stdout.write(f'  Product   {name:<24} created')

        self.stdout.write(self.style.SUCCESS('Sample products done.'))
        # French and Arabic names and descriptions
        call_command('translate_catalog', stdout=self.stdout)
