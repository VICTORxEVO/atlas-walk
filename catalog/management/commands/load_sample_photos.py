"""
python manage.py load_sample_photos

Downloads free Unsplash photos (https://unsplash.com/license) and attaches
one to each sample product that has no photo yet.

Why a command? The media/ folder is NOT in Git (uploaded files usually live
on a server, not in the code). So anyone who clones the project can run
this command to get the same photos.
"""
import urllib.request

from django.core.files.base import ContentFile
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.utils import translation

from catalog.models import Product, ProductImage

# Unsplash image addresses: https://images.unsplash.com/<photo id>
UNSPLASH = 'https://images.unsplash.com/{}?w=1000&q=80&fm=jpg&fit=crop&crop=entropy&ar=4:5'

PHOTOS = {
    'Toubkal Trail Tee': ('photo-1699959381686-2bb76f9a64c7', 'Man running down a mountain trail'),
    'Merzouga Light Tee': ('photo-1498581444814-7e44d2fbe0e2', 'Runner in a white tee on a dirt path'),
    'Essaouira Breeze Tee': ('photo-1556746834-2eb6bfdc8424', 'Man running by the sea'),
    'Ifrane Running Shorts': ('photo-1581889470536-467bdbe30cd0', 'Man in black shorts running on a road'),
    'Akchour Trail Shorts': ('photo-1504025468847-0e438279542c', 'Runner on a mountain edge'),
    'Atlas Thermal Tights': ('photo-1708738072588-1f0528ed1873', 'Runner in the snow'),
    'Agafay Track Pants': ('photo-1457449205106-d0aad138e99b', 'Man jogging in a tracksuit'),
    'Ourika Wind Jacket': ('photo-1506638794690-bbea5c6f0ab7', 'Man in a gray jacket running in a field'),
    'Oukaimeden Rain Shell': ('photo-1586919257548-66ec29b8c7ed', 'Man in a black jacket running on grass'),
    'Chefchaouen Hoodie': ('photo-1769857563471-2b152ba69844', 'Man in a hooded jacket on a blue path'),
    'Imlil Fleece Layer': ('photo-1762224691220-96a3335008a6', 'Man in a cap and fleece outdoors'),
    'Atlas Running Cap': ('photo-1739416729276-23deaf06a982', 'Man running on a mountain trail'),
}


def download(url):
    request = urllib.request.Request(url, headers={'User-Agent': 'atlas-walk-dev'})
    with urllib.request.urlopen(request, timeout=30) as response:
        return response.read()


class Command(BaseCommand):
    help = 'Download free Unsplash photos for the sample products.'

    # Sample data is written in English (the *_en columns), whatever language is active
    @translation.override('en')
    def handle(self, *args, **options):
        for name, (photo_id, alt_text) in PHOTOS.items():
            product = Product.objects.filter(name_en=name).first()
            if product is None:
                self.stdout.write(f'  {name:<24} no such product (run seed_products first)')
                continue
            if product.images.exists():
                self.stdout.write(f'  {name:<24} already has a photo')
                continue

            try:
                data = download(UNSPLASH.format(photo_id))
            except OSError as error:  # network problem, 404, etc.
                self.stdout.write(self.style.WARNING(f'  {name:<24} FAILED: {error}'))
                continue
            image = ProductImage(product=product, alt_text_en=alt_text, order=0)
            # save=True stores the file in media/products/ AND saves the row
            image.image.save(f'{product.slug}.jpg', ContentFile(data), save=True)
            self.stdout.write(f'  {name:<24} downloaded ({len(data) // 1024} KB)')

        self.stdout.write(self.style.SUCCESS('Photos done. Source: unsplash.com (free license).'))
        call_command('translate_catalog', stdout=self.stdout)  # French/Arabic photo descriptions
