"""Tests for reviews and ratings (step 7)."""
from decimal import Decimal
from io import StringIO

from django.contrib.auth import get_user_model
from django.core.management import call_command
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Product

from .models import Review

User = get_user_model()


class ReviewTests(TestCase):
    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)
        self.category = Category.objects.create(name='Tees')
        self.product = Product.objects.create(category=self.category, name='Tee', price=Decimal('100'))
        self.user = User.objects.create_user('sara@example.com', 'sara@example.com', 'x-Pass-2026',
                                             first_name='Sara', last_name='Amrani')
        self.url = reverse('reviews:submit', args=[self.product.slug])

    def post_review(self, **overrides):
        data = {'rating': 4, 'title': 'Nice', 'body': 'Good for running.'}
        data.update(overrides)
        return self.client.post(self.url, data)

    def test_write_review_updates_product_rating(self):
        self.client.force_login(self.user)
        response = self.post_review()
        self.assertRedirects(response, self.product.get_absolute_url() + '#reviews', fetch_redirect_response=False)
        self.product.refresh_from_db()
        self.assertEqual((self.product.rating_average, self.product.rating_count), (4, 1))

    def test_average_of_several_reviews_and_delete(self):
        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        Review.objects.create(product=self.product, user=other, rating=5, body='Great')
        review = Review.objects.create(product=self.product, user=self.user, rating=2, body='Meh')
        self.product.refresh_from_db()
        self.assertEqual((self.product.rating_average, self.product.rating_count), (3.5, 2))

        review.delete()  # e.g. from the admin: the signal still updates the rating
        self.product.refresh_from_db()
        self.assertEqual((self.product.rating_average, self.product.rating_count), (5, 1))

    def test_posting_again_edits_instead_of_duplicating(self):
        self.client.force_login(self.user)
        self.post_review(rating=2)
        self.post_review(rating=5, body='Changed my mind.')
        self.assertEqual(Review.objects.count(), 1)
        self.assertEqual(Review.objects.get().rating, 5)

    def test_invalid_rating_or_empty_text_shows_errors(self):
        self.client.force_login(self.user)
        for bad in [{'rating': ''}, {'rating': 6}, {'rating': 0}, {'body': ''}]:
            response = self.post_review(**bad)
            self.assertEqual(response.status_code, 400)
        self.assertContains(response, 'This field is required', status_code=400)
        self.assertFalse(Review.objects.exists())

        # Switching language from the review-error page goes to the product page, not 405
        switch = self.client.post(reverse('set_language'), {
            'language': 'fr',
            'next': response.context['lang_switch_next'],
        })
        self.assertEqual(switch.status_code, 302)
        self.assertTrue(switch.url.startswith('/fr/product/'))
        self.assertEqual(self.client.get(switch.url).status_code, 200)

    def test_guest_is_sent_to_login_then_back_to_product(self):
        response = self.post_review()
        self.assertEqual(response.status_code, 302)
        self.assertIn(reverse('accounts:login'), response.url)
        self.assertIn('%23reviews', response.url)
        self.assertFalse(Review.objects.exists())

    def test_can_only_delete_own_review(self):
        other = User.objects.create_user('omar@example.com', 'omar@example.com', 'x-Pass-2026')
        Review.objects.create(product=self.product, user=other, rating=5, body='Great')
        self.client.force_login(self.user)
        self.client.post(reverse('reviews:delete', args=[self.product.slug]))
        self.assertEqual(Review.objects.count(), 1)  # Omar's review is still there

    def test_review_text_is_escaped(self):
        Review.objects.create(product=self.product, user=self.user, rating=5, body='<script>alert(1)</script>')
        response = self.client.get(self.product.get_absolute_url())
        self.assertNotContains(response, '<script>alert(1)</script>')
        self.assertContains(response, '&lt;script&gt;')

    def test_product_page_shows_reviews_and_public_name_only(self):
        Review.objects.create(product=self.product, user=self.user, rating=5, title='Top', body='Great')
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, 'Sara A.')
        self.assertNotContains(response, 'sara@example.com')  # never show emails
        self.assertContains(response, 'Sign in to write a review')

    def test_author_name_ignores_whitespace_last_name(self):
        self.user.last_name = '   '
        self.user.save()
        review = Review.objects.create(product=self.product, user=self.user, rating=5, body='Great')
        self.assertEqual(review.author_name, 'Sara')

    def test_own_review_form_is_prefilled(self):
        Review.objects.create(product=self.product, user=self.user, rating=3, body='My words')
        self.client.force_login(self.user)
        response = self.client.get(self.product.get_absolute_url())
        self.assertContains(response, 'Edit your review')
        self.assertEqual(response.context['review_form'].instance.rating, 3)
        self.assertContains(response, 'My words')

    def test_top_rated_sort(self):
        best = Product.objects.create(category=self.category, name='Best Tee', price=Decimal('90'))
        Review.objects.create(product=best, user=self.user, rating=5, body='Great')
        Review.objects.create(product=self.product, user=self.user, rating=3, body='Ok')
        response = self.client.get(reverse('catalog:product_list'), {'sort': 'rating'})
        self.assertEqual([p.name for p in response.context['products']], ['Best Tee', 'Tee'])

    def test_seed_reviews_command(self):
        call_command('seed_reviews', stdout=StringIO())  # StringIO: swallow the printed text
        self.product.refresh_from_db()
        self.assertGreaterEqual(self.product.rating_count, 2)
        Review.objects.create(product=self.product, user=self.user, rating=1, body='Real review')
        call_command('seed_reviews', stdout=StringIO())  # running it twice is safe
        self.assertTrue(Review.objects.filter(user=self.user).exists())  # real reviews are kept
        self.product.refresh_from_db()
        self.assertEqual(Review.objects.filter(product=self.product).count(), self.product.rating_count)
