from django.contrib import admin

from .models import Review


@admin.register(Review)
class ReviewAdmin(admin.ModelAdmin):
    list_display = ['product', 'stars', 'title', 'user', 'created_at']
    list_filter = ['rating', 'created_at']
    search_fields = ['product__name', 'title', 'body', 'user__email']
    list_select_related = ['product', 'user']
    # Admins can read and delete reviews (e.g. spam), but not rewrite what customers said
    readonly_fields = ['product', 'user', 'rating', 'title', 'body', 'created_at', 'updated_at']

    def has_add_permission(self, request):
        return False

    @admin.display(description='rating', ordering='rating')
    def stars(self, obj):
        return '★' * obj.rating + '☆' * (5 - obj.rating)
