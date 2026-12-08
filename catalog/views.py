"""
Views = Python functions that answer a web request.
They get data from the database and pass it to a template (HTML).
"""
import math
from collections import Counter

from django.conf import settings
from django.core.paginator import Paginator
from django.db.models import CharField, Count, F, Max, Prefetch, Q, Value
from django.db.models.functions import Coalesce, NullIf
from django.shortcuts import get_object_or_404, render
from django.utils.translation import get_language
from django.utils.translation import gettext as _

from orders.models import OrderItem
from reviews.forms import ReviewForm

from .forms import ProductFilterForm
from .models import Category, Product, ProductVariant

PRODUCTS_PER_PAGE = 12


def _products_for_cards():
    """
    Active products + everything a product card needs, loaded efficiently.

    Without prefetch_related, Django would run one extra database query
    PER PRODUCT to get its photos and colors (the "N+1 queries" problem).
    With it, it runs just a few queries in total.
    """
    return (
        Product.objects.active()
        .select_related('category')
        .prefetch_related(
            'images',
            Prefetch('variants', queryset=ProductVariant.objects.select_related('color', 'size')),
        )
    )


def home(request):
    featured = _products_for_cards().filter(is_featured=True)[:4]  # one clean row
    # Count only the visible products in each category
    categories = Category.objects.annotate(
        product_count=Count('products', filter=Q(products__is_active=True)),
    ).order_by('order', 'name')
    return render(request, 'catalog/home.html', {
        'featured_products': featured,
        'categories': categories,
    })


def apply_filters(products, data):
    """
    Narrow down a list of products using the cleaned form data.
    Each .filter() adds a WHERE condition to the SQL query; nothing is
    loaded from the database until the page is actually shown.
    """
    query = data.get('q', '').strip()
    if query:
        # Q objects let us combine conditions with | (OR)
        # icontains = "contains, ignoring upper/lower case"
        # We look in every language (name_en, name_fr, name_ar...), so
        # "veste" finds the jacket even on the English page.
        condition = Q()
        for code, _name in settings.LANGUAGES:
            condition |= (
                Q(**{f'name_{code}__icontains': query})
                | Q(**{f'description_{code}__icontains': query})
                | Q(**{f'category__name_{code}__icontains': query})
            )
        products = products.filter(condition).distinct()

    if data.get('min_price') is not None:
        products = products.filter(price__gte=data['min_price'])  # gte = greater than or equal
    if data.get('max_price') is not None:
        products = products.filter(price__lte=data['max_price'])  # lte = less than or equal

    # Size and color must match the SAME variant, and it must be in stock.
    # Example: "M + Olive" only matches if "M - Olive" has stock > 0.
    variant_conditions = {'variants__stock__gt': 0}
    if data.get('size'):
        variant_conditions['variants__size__in'] = data['size']
    if data.get('color'):
        variant_conditions['variants__color__in'] = data['color']
    if len(variant_conditions) > 1:
        # distinct(): a product with 3 matching variants must appear only once
        products = products.filter(**variant_conditions).distinct()

    sort = data.get('sort') or 'newest'
    if sort == 'name':
        lang = (get_language() or settings.LANGUAGE_CODE).split('-')[0]
        if lang not in dict(settings.LANGUAGES):
            lang = settings.MODELTRANSLATION_DEFAULT_LANGUAGE
        default_lang = settings.MODELTRANSLATION_DEFAULT_LANGUAGE
        products = products.annotate(
            sort_name=Coalesce(
                NullIf(F(f'name_{lang}'), Value(''), output_field=CharField()),
                F(f'name_{default_lang}'),
                output_field=CharField(),
            ),
        )
        order = ['sort_name']
    else:
        order = {
            'newest': ['-created_at'],
            'price': ['price'],
            '-price': ['-price'],
            # Best average first; with equal stars, the one with more reviews wins
            'rating': ['-rating_average', '-rating_count'],
        }[sort]
    return products.order_by(*order, 'pk')


PRICE_STEP = 10  # the price filter moves by 10 MAD


def price_slider_context(data):
    """
    Numbers for the price slider: it goes from 0 to the most expensive
    product, rounded UP to the next 10 MAD (e.g. 699 -> 700).
    """
    most_expensive = Product.objects.active().aggregate(top=Max('price'))['top'] or 0
    ceiling = math.ceil(most_expensive / PRICE_STEP) * PRICE_STEP or PRICE_STEP

    low = data.get('min_price')
    high = data.get('max_price')
    return {
        'price_step': PRICE_STEP,
        'price_ceiling': ceiling,
        # Where the two slider handles start
        'price_low': min(max(int(low), 0), ceiling) if low is not None else 0,
        'price_high': min(max(int(high), 0), ceiling) if high is not None else ceiling,
    }


def product_list(request, category_slug=None):
    products = _products_for_cards()
    category = None
    if category_slug:
        category = get_object_or_404(Category, slug=category_slug)
        products = products.filter(category=category)

    # Read and validate the filters from the URL (?q=...&size=...)
    form = ProductFilterForm(request.GET)
    form.is_valid()  # bad values (e.g. min_price=abc) are ignored, not errors
    products = apply_filters(products, form.cleaned_data)

    # Paginator splits a long list into pages: ?page=2, ?page=3...
    page = Paginator(products, PRODUCTS_PER_PAGE).get_page(request.GET.get('page'))

    categories = Category.objects.annotate(
        product_count=Count('products', filter=Q(products__is_active=True)),
    ).order_by('order', 'name')
    return render(request, 'catalog/product_list.html', {
        'page': page,
        'products': page.object_list,
        'current_category': category,
        'categories': categories,
        'total_count': Product.objects.active().count(),
        'form': form,
        **price_slider_context(form.cleaned_data),
        'search_query': form.cleaned_data.get('q', ''),
        'active_filter_count': form.active_filters(),
    })


def review_context(request, product, review_form=None):
    """Everything the reviews section of the product page needs."""
    reviews = list(product.reviews.select_related('user'))  # newest first

    own_review = None
    if request.user.is_authenticated:
        own_review = next((r for r in reviews if r.user_id == request.user.id), None)
        if own_review:
            # Your own review is shown first
            reviews.remove(own_review)
            reviews.insert(0, own_review)
        if review_form is None:
            # Pre-filled with your review if you already wrote one
            review_form = ReviewForm(instance=own_review)

    # How many 5★, 4★, ... 1★ reviews, with a % for the little bars
    counts = Counter(r.rating for r in reviews)
    total = len(reviews)
    breakdown = [
        {'stars': stars, 'count': counts[stars], 'percent': round(counts[stars] * 100 / total) if total else 0}
        for stars in range(5, 0, -1)
    ]
    # People who really bought this product get a "Verified buyer" badge
    buyer_ids = set(
        OrderItem.objects
        .filter(product=product, order__status__in=['paid', 'shipped', 'delivered'])
        .values_list('order__user_id', flat=True)
    )
    for review in reviews:
        review.verified_buyer = review.user_id in buyer_ids

    return {
        'reviews': reviews,
        'own_review': own_review,
        'review_form': review_form,
        'rating_breakdown': breakdown,
    }


def product_detail(request, slug, review_form=None):
    # Find the product by its slug, or show a 404 "not found" page
    product = get_object_or_404(_products_for_cards(), slug=slug)
    variants = list(product.variants.all())

    # Unique colors and sizes of this product, in display order
    colors = sorted({v.color for v in variants}, key=lambda c: c.name)
    sizes = sorted({v.size for v in variants}, key=lambda s: s.order)

    # Data for JavaScript: which size/color combinations are in stock
    variant_data = [
        {'id': v.id, 'size': v.size_id, 'color': v.color_id, 'stock': v.stock}
        for v in variants
    ]

    related = (
        _products_for_cards()
        .filter(category=product.category)
        .exclude(pk=product.pk)[:4]
    )
    return render(request, 'catalog/product_detail.html', {
        'product': product,
        'colors': colors,
        'sizes': sizes,
        'variant_data': variant_data,
        'cart_max_quantity': settings.CART_MAX_QUANTITY,
        # Texts the JavaScript shows, translated here in Python
        'js_texts': {
            'selectSize': _('Select a size'),
            'add': _('Add to cart'),
            'soldOut': _('Sold out'),
            'inStock': _('In stock'),
            'fewLeft': _('Only __N__ left'),
            'unavailable': _('Not available in this color'),
            'adding': _('Adding…'),
            'viewCart': _('View cart'),
            'error': _('Something went wrong. Please try again.'),
        },
        'related_products': related,
        'current_category': product.category,
        'lang_switch_next': product.get_absolute_url() + ('#reviews' if review_form is not None else ''),
        **review_context(request, product, review_form),
    })
