"""
Orders.

    User 1 ──< many Order 1 ──< many OrderItem

An OrderItem keeps a COPY of the product name, size, color and price at the
moment of buying. If the price changes later in the admin (or the product is
deleted), old orders and receipts still show what the customer really paid.
"""
from decimal import Decimal

from django.conf import settings
from django.db import models
from django.urls import reverse
from django.utils.translation import gettext_lazy as _


class Order(models.Model):
    # "choices": the status can only be one of these values
    class Status(models.TextChoices):
        PENDING = 'pending', _('Awaiting payment')
        PAID = 'paid', _('Paid')
        SHIPPED = 'shipped', _('Shipped')
        DELIVERED = 'delivered', _('Delivered')
        CANCELLED = 'cancelled', _('Cancelled')

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT,  # never lose order history
        related_name='orders', verbose_name=_('customer'),
    )
    status = models.CharField(_('status'), max_length=12, choices=Status.choices, default=Status.PENDING)

    # Delivery address
    full_name = models.CharField(_('full name'), max_length=120)
    phone = models.CharField(_('phone'), max_length=20)
    address = models.CharField(_('address'), max_length=255)
    city = models.CharField(_('city'), max_length=80)
    postal_code = models.CharField(_('postal code'), max_length=10, blank=True)

    # Money (DecimalField, never float), copied from the cart at checkout
    subtotal = models.DecimalField(_('subtotal'), max_digits=10, decimal_places=2)
    shipping = models.DecimalField(_('delivery'), max_digits=10, decimal_places=2)
    total = models.DecimalField(_('total'), max_digits=10, decimal_places=2)

    # Stripe ids, to find the payment again
    stripe_session_id = models.CharField(max_length=255, blank=True, db_index=True)
    stripe_payment_intent = models.CharField(max_length=255, blank=True)

    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    paid_at = models.DateTimeField(_('paid at'), null=True, blank=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = _('order')
        verbose_name_plural = _('orders')

    def __str__(self):
        return self.number

    @property
    def number(self):
        """A friendly order number: AW-000042."""
        return f'AW-{self.pk:06d}' if self.pk else 'AW-new'

    def get_absolute_url(self):
        return reverse('orders:detail', args=[self.pk])

    @property
    def is_paid(self):
        return self.status in {self.Status.PAID, self.Status.SHIPPED, self.Status.DELIVERED}

    @property
    def item_count(self):
        return sum(item.quantity for item in self.items.all())


class OrderItem(models.Model):
    order = models.ForeignKey(Order, on_delete=models.CASCADE, related_name='items', verbose_name=_('order'))
    # SET_NULL: if the product is deleted one day, the order line stays
    product = models.ForeignKey(
        'catalog.Product', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='order_items', verbose_name=_('product'),
    )
    variant = models.ForeignKey(
        'catalog.ProductVariant', on_delete=models.SET_NULL, null=True, blank=True,
        related_name='order_items', verbose_name=_('variant'),
    )
    # Copies, frozen at the moment of buying
    product_name = models.CharField(_('product'), max_length=150)
    size = models.CharField(_('size'), max_length=10)
    color = models.CharField(_('color'), max_length=40)
    unit_price = models.DecimalField(_('unit price'), max_digits=8, decimal_places=2)
    quantity = models.PositiveIntegerField(_('quantity'))

    class Meta:
        verbose_name = _('order item')
        verbose_name_plural = _('order items')

    def __str__(self):
        return f'{self.quantity} × {self.product_name} ({self.size}, {self.color})'

    @property
    def line_total(self):
        return (self.unit_price or Decimal('0')) * (self.quantity or 0)
