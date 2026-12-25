"""Tests for order numbers (2026-26-11_00) and the admin dashboard."""
from datetime import datetime
from datetime import timezone as dt_timezone
from decimal import Decimal
from importlib import import_module

from django.apps import apps
from django.contrib.auth import get_user_model
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone, translation

from .dashboard import build_dashboard
from .models import Order

User = get_user_model()


class OrderBase(TestCase):
    def setUp(self):
        translation.activate('en')
        self.addCleanup(translation.deactivate)
        self.user = User.objects.create_user('sara@example.com', 'sara@example.com', 'x-Pass-2026')

    def make_order(self, status='paid', total='100'):
        return Order.objects.create(
            user=self.user, status=status, full_name='Sara', phone='0612345678',
            address='12 Rue Atlas', city='Rabat', subtotal=Decimal(total), shipping=Decimal('0'),
            total=Decimal(total),
        )


class OrderNumberTests(OrderBase):
    def test_first_order_of_the_day_ends_with_00(self):
        today = timezone.localdate()
        first = self.make_order()
        self.assertEqual(first.order_number, f'{today:%Y}-{today:%d}-{today:%m}_00')
        self.assertEqual(first.number, first.order_number)

    def test_numbers_count_up_within_a_day(self):
        today = timezone.localdate()
        numbers = [self.make_order().order_number for _ in range(3)]
        self.assertEqual(numbers, [f'{today:%Y}-{today:%d}-{today:%m}_{n:02d}' for n in range(3)])

    def test_number_is_never_changed_when_saved_again(self):
        order = self.make_order()
        before = order.order_number
        order.status = Order.Status.SHIPPED
        order.save()
        self.assertEqual(Order.objects.get(pk=order.pk).order_number, before)

    def test_numbers_are_unique(self):
        self.make_order()
        self.make_order()
        self.assertEqual(Order.objects.values('order_number').distinct().count(), 2)


class DashboardTests(OrderBase):
    def setUp(self):
        super().setUp()
        self.make_order(status='paid', total='100')
        self.make_order(status='pending', total='50')
        self.make_order(status='cancelled', total='30')
        self.staff = User.objects.create_superuser('boss', 'boss@example.com', 'x-Pass-2026')

    def test_numbers_only_count_real_orders(self):
        stats = build_dashboard()
        self.assertEqual(stats['all_time'], {'orders': 1, 'revenue': Decimal('100')})
        self.assertEqual(stats['today'], {'orders': 1, 'revenue': Decimal('100')})
        self.assertEqual(stats['awaiting_payment'], 1)
        self.assertEqual(stats['cancelled'], 1)
        self.assertEqual(len(stats['days']), 30)
        self.assertEqual(stats['days'][-1]['orders'], 1)  # today is the last bar
        self.assertEqual(stats['monthly'][0]['orders'], 1)

    def test_cancelled_card_tells_paid_orders_apart(self):
        self.client.force_login(self.staff)
        url = reverse('admin:orders_dashboard')
        self.assertContains(self.client.get(url), 'never paid')

        Order.objects.filter(status='cancelled').update(paid_at=timezone.now())
        self.assertEqual(build_dashboard()['cancelled_paid'], 1)
        response = self.client.get(url)
        self.assertContains(response, '1 had been paid')
        self.assertNotContains(response, 'never paid')

    def test_migration_numbers_old_orders(self):
        migration = import_module('orders.migrations.0004_number_old_orders')
        order = Order.objects.order_by('pk').first()
        Order.objects.filter(pk=order.pk).update(
            order_number='', created_at=datetime(2025, 3, 5, 12, tzinfo=dt_timezone.utc),
        )
        migration.number_old_orders(apps, None)
        order.refresh_from_db()
        self.assertEqual(order.order_number, '2025-05-03_00')

    def test_staff_can_open_the_dashboard(self):
        self.client.force_login(self.staff)
        response = self.client.get(reverse('admin:orders_dashboard'))
        self.assertEqual(response.status_code, 200)
        self.assertContains(response, 'All-time orders')
        self.assertContains(response, 'Orders per day')

    def test_orders_list_links_to_dashboard(self):
        self.client.force_login(self.staff)
        self.assertContains(self.client.get(reverse('admin:orders_order_changelist')), 'Dashboard')

    def test_customers_cannot_open_the_dashboard(self):
        self.client.force_login(self.user)
        self.assertEqual(self.client.get(reverse('admin:orders_dashboard')).status_code, 302)

    def test_dashboard_attributes_revenue_to_paid_at_not_created_at(self):
        from datetime import timedelta
        order = Order.objects.create(
            user=self.user, status='paid', full_name='Sara', phone='0612345678',
            address='12 Rue Atlas', city='Rabat', subtotal=Decimal('250'),
            shipping=Decimal('0'), total=Decimal('250'), paid_at=timezone.now(),
        )
        # Backdate created_at to 40 days ago (outside the 30-day window & previous month)
        Order.objects.filter(pk=order.pk).update(created_at=timezone.now() - timedelta(days=40))
        stats = build_dashboard()
        self.assertEqual(stats['today'], {'orders': 2, 'revenue': Decimal('350')})
        self.assertEqual(stats['days'][-1]['orders'], 2)
