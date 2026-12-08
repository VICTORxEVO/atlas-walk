"""Tests for user accounts (step 6)."""
import re
from decimal import Decimal
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core import mail
from django.test import TestCase
from django.urls import reverse
from django.utils import translation

from catalog.models import Category, Color, Product, ProductVariant, Size

User = get_user_model()
PASSWORD = 'Trail-Run-2026!'


class AccountTests(TestCase):
    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)

    def make_user(self, email='sara@example.com', **extra):
        return User.objects.create_user(username=email, email=email, password=PASSWORD, first_name='Sara', **extra)

    def signup(self, **overrides):
        data = {'first_name': 'Sara', 'email': 'Sara@Example.com', 'password1': PASSWORD, 'password2': PASSWORD}
        data.update(overrides)
        return self.client.post(reverse('accounts:signup'), data)

    # ---------- sign up ----------
    def test_signup_creates_user_and_logs_in(self):
        response = self.signup()
        self.assertRedirects(response, reverse('accounts:dashboard'))
        user = User.objects.get()
        self.assertEqual(user.email, 'sara@example.com')      # saved in lowercase
        self.assertEqual(user.username, 'sara@example.com')
        self.assertNotEqual(user.password, PASSWORD)          # never stored in clear text
        self.assertEqual(int(self.client.session['_auth_user_id']), user.pk)

    def test_signup_refuses_duplicate_email_any_case(self):
        self.make_user('sara@example.com')
        response = self.signup(email='SARA@example.com')
        self.assertContains(response, 'already exists')
        self.assertEqual(User.objects.count(), 1)

    def test_signup_refuses_weak_or_mismatched_password(self):
        self.signup(password1='123', password2='123')
        self.signup(password2='something-else-2026')
        self.assertEqual(User.objects.count(), 0)

    def test_signup_goes_back_to_next_page_but_not_to_other_sites(self):
        response = self.client.post(reverse('accounts:signup') + '?next=/en/cart/', {
            'first_name': 'Sara', 'email': 'a@example.com', 'password1': PASSWORD, 'password2': PASSWORD,
            'next': '/en/cart/'})
        self.assertRedirects(response, '/en/cart/', fetch_redirect_response=False)

        self.client.logout()
        response = self.client.post(reverse('accounts:signup'), {
            'first_name': 'Evil', 'email': 'b@example.com', 'password1': PASSWORD, 'password2': PASSWORD,
            'next': 'https://evil.example.com/'})
        self.assertRedirects(response, reverse('accounts:dashboard'))

    # ---------- login / logout ----------
    def test_login_with_email_any_case(self):
        self.make_user()
        response = self.client.post(reverse('accounts:login'), {'username': 'SARA@example.com', 'password': PASSWORD})
        self.assertRedirects(response, reverse('accounts:dashboard'))

    def test_admin_can_still_login_with_username(self):
        User.objects.create_superuser('boss', 'boss@example.com', PASSWORD)
        self.assertTrue(self.client.login(username='boss', password=PASSWORD))

    def test_wrong_password_shows_friendly_error(self):
        self.make_user()
        response = self.client.post(reverse('accounts:login'), {'username': 'sara@example.com', 'password': 'nope'})
        self.assertContains(response, 'Wrong email or password')

    def test_login_hashes_once_for_unknown_or_wrong_password(self):
        user = self.make_user()
        demo = User.objects.create_user(username='demo@example.com', email='demo@example.com')
        demo.set_unusable_password()
        demo.save()

        from django.contrib.auth.hashers import PBKDF2PasswordHasher
        with patch.object(PBKDF2PasswordHasher, 'encode', wraps=PBKDF2PasswordHasher().encode) as encode_spy:
            self.client.login(username='nobody@example.com', password='wrong')
            self.assertEqual(encode_spy.call_count, 1)

            encode_spy.reset_mock()
            self.client.login(username=user.email, password='wrong')
            self.assertEqual(encode_spy.call_count, 1)

            encode_spy.reset_mock()
            self.client.login(username=demo.email, password='wrong')
            self.assertEqual(encode_spy.call_count, 1)

    def test_logout_needs_post(self):
        user = self.make_user()
        self.client.force_login(user)
        self.assertEqual(self.client.get(reverse('accounts:logout')).status_code, 405)
        self.client.post(reverse('accounts:logout'))
        self.assertNotIn('_auth_user_id', self.client.session)

    # ---------- account page ----------
    def test_account_page_requires_login(self):
        response = self.client.get(reverse('accounts:dashboard'))
        self.assertRedirects(response, reverse('accounts:login') + '?next=' + reverse('accounts:dashboard'))

    def test_update_profile(self):
        user = self.make_user()
        self.client.force_login(user)
        response = self.client.post(reverse('accounts:dashboard'), {
            'first_name': 'Sara', 'last_name': 'Amrani', 'email': 'new@example.com'})
        self.assertRedirects(response, reverse('accounts:dashboard'))
        user.refresh_from_db()
        self.assertEqual((user.last_name, user.email, user.username), ('Amrani', 'new@example.com', 'new@example.com'))

    def test_failed_profile_update_does_not_show_unsaved_name(self):
        # Bug found in review: a form with an error used to change the header name anyway
        self.client.force_login(self.make_user())
        response = self.client.post(reverse('accounts:dashboard'), {
            'first_name': 'Hacker', 'last_name': '', 'email': 'not-an-email'})
        self.assertEqual(response.status_code, 200)
        header_link = re.search(r'class="account-link">(.*?)</a>', response.content.decode(), re.S).group(1)
        self.assertIn('Sara', header_link)
        self.assertNotIn('Hacker', header_link)
        self.assertEqual(User.objects.get().first_name, 'Sara')

    def test_signup_refuses_email_longer_than_username_limit(self):
        long_email = 'a' * 145 + '@example.com'  # 157 characters, but username max is 150
        response = self.signup(email=long_email)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(User.objects.count(), 0)

    def test_signup_page_has_password_meter_and_match_check(self):
        response = self.client.get(reverse('accounts:signup'))
        self.assertContains(response, 'data-pw-meter')
        self.assertContains(response, 'data-pw-match')

    def test_header_shows_first_name_when_logged_in(self):
        self.client.force_login(self.make_user())
        self.assertContains(self.client.get(reverse('catalog:home')), 'Sara')

    # ---------- passwords ----------
    def test_change_password(self):
        user = self.make_user()
        self.client.force_login(user)
        response = self.client.post(reverse('accounts:password_change'), {
            'old_password': PASSWORD, 'new_password1': 'New-Pass-Atlas-99', 'new_password2': 'New-Pass-Atlas-99'})
        self.assertRedirects(response, reverse('accounts:password_change_done'))
        user.refresh_from_db()
        self.assertTrue(user.check_password('New-Pass-Atlas-99'))

    def test_password_reset_email_and_link(self):
        user = self.make_user()
        self.client.post(reverse('accounts:password_reset'), {'email': 'sara@example.com'})
        self.assertEqual(len(mail.outbox), 1)  # in tests, emails are kept in mail.outbox
        link = re.search(r'https?://[^\s]+', mail.outbox[0].body).group()

        # The link redirects once to a "safe" URL, then shows the form
        response = self.client.get(link, follow=True)
        form_url = response.redirect_chain[-1][0]
        self.client.post(form_url, {'new_password1': 'Fresh-Atlas-Pass-1', 'new_password2': 'Fresh-Atlas-Pass-1'})
        user.refresh_from_db()
        self.assertTrue(user.check_password('Fresh-Atlas-Pass-1'))

    def test_password_reset_does_not_reveal_unknown_emails(self):
        response = self.client.post(reverse('accounts:password_reset'), {'email': 'nobody@example.com'})
        self.assertRedirects(response, reverse('accounts:password_reset_done'))  # same page as a real email
        self.assertEqual(len(mail.outbox), 0)

    # ---------- the cart survives logging in ----------
    def test_cart_is_kept_after_login(self):
        size = Size.objects.create(name='M')
        color = Color.objects.create(name='Olive', hex_code='#556B2F')
        product = Product.objects.create(category=Category.objects.create(name='Tees'), name='Tee', price=Decimal('100'))
        variant = ProductVariant.objects.create(product=product, size=size, color=color, stock=5)
        self.client.post(reverse('cart:add'), {'product': product.id, 'size': size.id, 'color': color.id, 'quantity': 2})

        self.make_user()
        self.client.post(reverse('accounts:login'), {'username': 'sara@example.com', 'password': PASSWORD})
        self.assertEqual(self.client.session['cart'], {str(variant.id): 2})

    def test_signup_integrity_error_returns_form_error_not_500(self):
        from django.db import IntegrityError
        with patch('accounts.forms.SignUpForm.save', side_effect=IntegrityError('duplicate')):
            response = self.signup(email='race@example.com')
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email already exists.')

    def test_profile_integrity_error_returns_form_error_not_500(self):
        from django.db import IntegrityError
        self.client.force_login(self.make_user())
        with patch('accounts.forms.ProfileForm.save', side_effect=IntegrityError('duplicate')):
            response = self.client.post(reverse('accounts:dashboard'), {
                'first_name': 'Sara', 'last_name': 'Amrani', 'email': 'taken@example.com',
            })
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'An account with this email already exists.')
