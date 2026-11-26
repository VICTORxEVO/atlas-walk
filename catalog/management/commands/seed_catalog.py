"""
A custom command:   python manage.py seed_catalog

It fills the database with the basic lists the store needs (categories,
sizes, colors). Safe to run many times: it never creates duplicates.
"""
from django.core.management.base import BaseCommand
from django.utils import translation

from catalog.models import Category, Color, Size

CATEGORIES = [
    ('Running T-Shirts', 'Light, breathable tees for every run.'),
    ('Running Shorts', 'Freedom of movement, mile after mile.'),
    ('Tights & Pants', 'For cold mornings and long trails.'),
    ('Jackets', 'Wind and rain protection for the outdoors.'),
    ('Hoodies & Layers', 'Warm layers for walks and recovery.'),
    ('Accessories', 'Caps, socks and essentials.'),
]

SIZES = ['S', 'M', 'L', 'XL']

# (name, hex code) — earthy, outdoor tones
COLORS = [
    ('Black', '#1F1F1C'),
    ('White', '#F7F5F0'),
    ('Olive', '#556B2F'),
    ('Sand', '#C8B68E'),
    ('Atlas Red', '#A0482F'),   # Marrakech ochre-red
    ('Navy', '#1E2A44'),
    ('Stone Gray', '#8A8A82'),
]


class Command(BaseCommand):
    help = 'Create the default categories, sizes and colors.'

    # Sample data is written in English (the *_en columns), whatever language is active
    @translation.override('en')
    def handle(self, *args, **options):
        for order, (name, description) in enumerate(CATEGORIES):
            # get_or_create: create only if it does not exist yet
            _, created = Category.objects.get_or_create(
                name=name, defaults={'description': description, 'order': order},
            )
            self._report('Category', name, created)

        for order, name in enumerate(SIZES):
            _, created = Size.objects.get_or_create(name=name, defaults={'order': order})
            self._report('Size', name, created)

        for name, hex_code in COLORS:
            _, created = Color.objects.get_or_create(name=name, defaults={'hex_code': hex_code})
            self._report('Color', name, created)

        self.stdout.write(self.style.SUCCESS('Catalog seed done.'))

    def _report(self, kind, name, created):
        status = 'created' if created else 'already exists'
        self.stdout.write(f'  {kind:<9} {name:<18} {status}')
