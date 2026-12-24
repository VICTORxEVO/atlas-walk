from django.contrib import admin
from django.db import transaction
from django.template.response import TemplateResponse
from django.urls import path
from django.utils import timezone
from django.utils.translation import gettext_lazy as _

from .dashboard import build_dashboard
from .models import Order, OrderItem
from .payments import deduct_order_stock, restock_order


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ['product_name', 'size', 'color', 'unit_price', 'quantity', 'short_quantity', 'line_total']
    readonly_fields = fields  # what was bought can't be changed afterwards

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['order_number', 'user', 'full_name', 'city', 'total', 'status', 'oversold', 'created_at']
    list_filter = ['status', 'oversold', 'created_at', 'city']
    # The shop owner changes the status from the list: paid -> shipped -> delivered
    list_editable = ['status']
    search_fields = ['order_number', 'full_name', 'user__email', 'phone', 'city']
    list_select_related = ['user']
    date_hierarchy = 'created_at'
    inlines = [OrderItemInline]
    readonly_fields = ['order_number', 'user', 'subtotal', 'shipping', 'total', 'stripe_session_id',
                       'stripe_payment_intent', 'created_at', 'paid_at', 'oversold']
    fieldsets = [
        (None, {'fields': ['order_number', 'user', 'status', 'oversold']}),
        (_('Delivery'), {'fields': ['full_name', 'phone', 'address', 'city', 'postal_code']}),
        (_('Payment'), {'fields': ['subtotal', 'shipping', 'total', 'paid_at',
                                   'stripe_session_id', 'stripe_payment_intent', 'created_at']}),
    ]

    def has_add_permission(self, request):
        return False  # orders are only created by the checkout

    def save_model(self, request, obj, form, change):
        if not change or 'status' not in form.changed_data:
            return super().save_model(request, obj, form, change)

        with transaction.atomic():
            old = Order.objects.select_for_update().get(pk=obj.pk)
            if not old.is_paid and obj.is_paid:
                deduct_order_stock(obj)
                if not obj.paid_at:
                    obj.paid_at = timezone.now()
            elif old.is_paid and not obj.is_paid:
                restock_order(obj)
            super().save_model(request, obj, form, change)

    # ---------- Dashboard page at /admin/orders/order/dashboard/ ----------
    def get_urls(self):
        custom = [
            path('dashboard/', self.admin_site.admin_view(self.dashboard_view), name='orders_dashboard'),
        ]
        return custom + super().get_urls()

    def dashboard_view(self, request):
        context = {
            **self.admin_site.each_context(request),
            'title': _('Orders dashboard'),
            'opts': self.model._meta,
            **build_dashboard(),
        }
        return TemplateResponse(request, 'admin/orders/dashboard.html', context)
