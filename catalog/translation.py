"""
Which model fields are translated (django-modeltranslation).

For each field listed here, modeltranslation adds one column per language:
    name  ->  name_en, name_fr, name_ar
and "product.name" automatically returns the text of the current language
(/fr/ pages get name_fr, falling back to English if it's empty).
"""
from modeltranslation.translator import TranslationOptions, register

from .models import Category, Color, Product, ProductImage


@register(Category)
class CategoryTranslation(TranslationOptions):
    fields = ('name', 'description')


@register(Product)
class ProductTranslation(TranslationOptions):
    fields = ('name', 'description')


@register(Color)
class ColorTranslation(TranslationOptions):
    fields = ('name',)


@register(ProductImage)
class ProductImageTranslation(TranslationOptions):
    fields = ('alt_text',)
