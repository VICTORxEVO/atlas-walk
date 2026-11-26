"""
Admin panel setup: tells Django how to show our models at /admin/.
With this, you can add/edit/delete products without writing code.
"""
from django.contrib import admin
from django.db.models import Sum
from django.utils.html import format_html
from django.utils.translation import gettext_lazy as _
# TranslationAdmin shows one box per language (name [en], name [fr], name [ar])
# for the fields listed in catalog/translation.py
from modeltranslation.admin import TranslationAdmin, TranslationTabularInline

from .models import Category, Color, Product, ProductImage, ProductVariant, Size

# Branding at the top of the admin pages
admin.site.site_header = 'Atlas Walk — Admin'
admin.site.site_title = 'Atlas Walk Admin'
admin.site.index_title = _('Store management')


@admin.register(Category)
class CategoryAdmin(TranslationAdmin):
    list_display = ['name', 'slug', 'order', 'product_count']
    list_editable = ['order']  # change the order directly in the list
    prepopulated_fields = {'slug': ['name']}  # slug fills itself while you type
    search_fields = ['name']

    @admin.display(description=_('products'))
    def product_count(self, obj):
        return obj.products.count()


@admin.register(Size)
class SizeAdmin(admin.ModelAdmin):
    list_display = ['name', 'order']
    list_editable = ['order']


@admin.register(Color)
class ColorAdmin(TranslationAdmin):
    list_display = ['name', 'swatch', 'hex_code']
    search_fields = ['name']

    @admin.display(description=_('color'))
    def swatch(self, obj):
        # format_html escapes values safely (prevents HTML injection)
        return format_html(
            '<span style="display:inline-block;width:18px;height:18px;'
            'border-radius:50%;border:1px solid #ccc;background:{}"></span>',
            obj.hex_code,
        )


# "Inlines" = edit photos and variants INSIDE the product page
class ProductImageInline(TranslationTabularInline):
    model = ProductImage
    extra = 1  # one empty row ready for a new photo
    fields = ['preview', 'image', 'alt_text', 'order']
    readonly_fields = ['preview']

    @admin.display(description=_('preview'))
    def preview(self, obj):
        if obj.pk and obj.image:
            return format_html('<img src="{}" style="height:60px;border-radius:4px">', obj.image.url)
        return '—'


class ProductVariantInline(admin.TabularInline):
    model = ProductVariant
    extra = 1
    fields = ['size', 'color', 'stock']


@admin.register(Product)
class ProductAdmin(TranslationAdmin):
    list_display = ['thumbnail', 'name', 'category', 'price', 'stock', 'rating', 'is_active', 'is_featured']
    list_display_links = ['thumbnail', 'name']
    list_editable = ['price', 'is_active', 'is_featured']
    list_filter = ['category', 'is_active', 'is_featured', 'variants__size', 'variants__color']
    search_fields = ['name_en', 'name_fr', 'name_ar', 'description_en']
    prepopulated_fields = {'slug': ['name']}
    inlines = [ProductImageInline, ProductVariantInline]
    fieldsets = [
        (None, {'fields': ['name', 'slug', 'category', 'price', 'description']}),
        (_('Visibility'), {'fields': ['is_active', 'is_featured']}),
    ]

    def get_queryset(self, request):
        # Load stock totals and photos in a few queries instead of one per row
        return (
            super().get_queryset(request)
            .select_related('category')
            .prefetch_related('images')
            .annotate(stock_total=Sum('variants__stock'))
        )

    @admin.display(description=_('stock'), ordering='stock_total')
    def stock(self, obj):
        return obj.stock_total or 0

    @admin.display(description=_('rating'), ordering='rating_average')
    def rating(self, obj):
        if not obj.rating_count:
            return '—'
        return f'★ {obj.rating_average:.1f} ({obj.rating_count})'

    @admin.display(description='')
    def thumbnail(self, obj):
        image = obj.main_image
        if image:
            return format_html('<img src="{}" style="height:40px;border-radius:4px">', image.image.url)
        return '—'
