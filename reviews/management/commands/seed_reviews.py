"""
Adds demo reviews so the shop doesn't look empty.

    python manage.py seed_reviews

Creates a few demo customers (they can't log in: no usable password) and
gives each product 2 to 6 reviews. Running it again replaces the demo
reviews, it never touches reviews written by real accounts.
"""
import random

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand

from catalog.models import Product
from reviews.models import Review

DEMO_DOMAIN = 'demo.atlaswalk.local'
DEMO_PEOPLE = [
    ('Youssef', 'Benali'), ('Amine', 'Tazi'), ('Karim', 'El Idrissi'), ('Omar', 'Chraibi'),
    ('Mehdi', 'Alaoui'), ('Hamza', 'Bennani'), ('Rachid', 'Ouazzani'), ('Ilyas', 'Fassi'),
]
# (stars, title, text)
DEMO_REVIEWS = [
    (5, 'Perfect for long runs', 'Light, dries fast and never rubs. I did a 20 km run in the Atlas foothills with it, no complaints.'),
    (5, 'Great quality', 'The fabric feels premium and the fit is exactly what I expected. Ordering a second color.'),
    (5, '', 'Comfortable from the first wear. Washed it many times and it still looks new.'),
    (4, 'Very good, runs a bit small', 'Really nice piece, but I would take one size up if you are between two sizes.'),
    (4, 'Good value', 'Solid for the price. Breathes well in the Marrakech heat.'),
    (4, '', 'Nice color and good stitching. Pockets could be a little bigger.'),
    (3, 'Okay', 'Does the job for walking, but I expected a softer fabric.'),
    (5, 'My new favorite', 'I wear it for running and on the weekend. Simple and well made.'),
]


class Command(BaseCommand):
    help = 'Create demo reviews for every product.'

    def handle(self, *args, **options):
        rng = random.Random(7)  # fixed "seed": same reviews every time you run it
        User = get_user_model()

        customers = []
        for first, last in DEMO_PEOPLE:
            email = f'{first.lower()}@{DEMO_DOMAIN}'
            user, created = User.objects.get_or_create(
                username=email, defaults={'email': email, 'first_name': first, 'last_name': last},
            )
            if created:
                user.set_unusable_password()  # demo people can't log in
                user.save()
            customers.append(user)

        # Start clean: remove old DEMO reviews only (signals update the ratings)
        Review.objects.filter(user__in=customers).delete()

        total = 0
        for product in Product.objects.active():
            count = rng.randint(2, 6)
            # sample() picks without repeats: different people AND different texts
            for user, (stars, title, body) in zip(rng.sample(customers, count), rng.sample(DEMO_REVIEWS, count)):
                # .create() (not bulk_create) so the signal updates the product rating
                Review.objects.create(product=product, user=user, rating=stars, title=title, body=body)
                total += 1

        self.stdout.write(self.style.SUCCESS(f'Created {total} demo reviews.'))
