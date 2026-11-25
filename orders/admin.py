from django.contrib import admin
from django.utils.translation import gettext_lazy as _

from .models import Order, OrderItem


class OrderItemInline(admin.TabularInline):
    model = OrderItem
    extra = 0
    can_delete = False
    fields = ['product_name', 'size', 'color', 'unit_price', 'quantity', 'line_total']
    readonly_fields = fields  # what was bought can't be changed afterwards

    def has_add_permission(self, request, obj=None):
        return False


@admin.register(Order)
class OrderAdmin(admin.ModelAdmin):
    list_display = ['number', 'user', 'full_name', 'city', 'total', 'status', 'created_at']
    list_filter = ['status', 'created_at', 'city']
    # The shop owner changes the status from the list: paid -> shipped -> delivered
    list_editable = ['status']
    search_fields = ['id', 'full_name', 'user__email', 'phone', 'city']
    list_select_related = ['user']
    date_hierarchy = 'created_at'
    inlines = [OrderItemInline]
    readonly_fields = ['user', 'subtotal', 'shipping', 'total', 'stripe_session_id',
                       'stripe_payment_intent', 'created_at', 'paid_at']
    fieldsets = [
        (None, {'fields': ['user', 'status']}),
        (_('Delivery'), {'fields': ['full_name', 'phone', 'address', 'city', 'postal_code']}),
        (_('Payment'), {'fields': ['subtotal', 'shipping', 'total', 'paid_at',
                                   'stripe_session_id', 'stripe_payment_intent', 'created_at']}),
    ]

    @admin.display(description=_('order'), ordering='id')
    def number(self, obj):
        return obj.number

    def has_add_permission(self, request):
        return False  # orders are only created by the checkout
