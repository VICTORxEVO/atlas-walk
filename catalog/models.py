"""
Models = the shape of our data.

Each class below becomes a TABLE in the database, and each field becomes a
COLUMN. Django writes the SQL for us.

How the pieces connect:

    Category 1 ──< many Product
    Product  1 ──< many ProductImage   (photos)
    Product  1 ──< many ProductVariant (one per size + color, with its stock)
    Size / Color are small lists reused by all variants.
"""
from django.core.validators import MinValueValidator, RegexValidator
from django.db import models
from django.urls import reverse
from django.utils.text import slugify
from django.utils.translation import gettext_lazy as _


def _unique_slug(instance, fallback):
    """'trail-tee', and if taken: 'trail-tee-2', 'trail-tee-3'..."""
    # Always from the English name (name_en, added by modeltranslation), so URLs stay readable
    # and non-Latin names (e.g. "السترات") never produce an empty slug.
    base = slugify(getattr(instance, 'name_en', None) or instance.name) or fallback
    model = type(instance)
    slug, n = base, 2
    while model.objects.filter(slug=slug).exclude(pk=instance.pk).exists():
        slug = f'{base}-{n}'
        n += 1
    return slug


class TimeStampedModel(models.Model):
    """Adds 'created' and 'updated' dates to any model that inherits it."""

    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        abstract = True  # no table for this class itself


class Category(TimeStampedModel):
    """A group of products, e.g. 'Running T-Shirts' or 'Jackets'."""

    name = models.CharField(_('name'), max_length=100, unique=True)
    # slug = URL-friendly version of the name: "Running T-Shirts" -> "running-t-shirts"
    slug = models.SlugField(_('slug'), max_length=120, unique=True, blank=True)
    description = models.TextField(_('description'), blank=True)
    order = models.PositiveIntegerField(_('display order'), default=0)

    class Meta:
        ordering = ['order', 'name']
        verbose_name = _('category')
        verbose_name_plural = _('categories')

    def __str__(self):
        # This is what you see in the admin panel lists
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, 'category')
        super().save(*args, **kwargs)


class Size(models.Model):
    """A clothing size: S, M, L, XL..."""

    name = models.CharField(_('name'), max_length=10, unique=True)
    order = models.PositiveIntegerField(_('display order'), default=0)

    class Meta:
        ordering = ['order']  # S before M before L, not alphabetical
        verbose_name = _('size')
        verbose_name_plural = _('sizes')

    def __str__(self):
        return self.name


class Color(models.Model):
    """A color with its hex code, so we can show a small colored dot."""

    name = models.CharField(_('name'), max_length=40, unique=True)
    hex_code = models.CharField(
        _('hex code'),
        max_length=7,
        help_text='e.g. #556B2F',
        validators=[RegexValidator(r'^#[0-9A-Fa-f]{6}$', _('Enter a valid 6-digit hex color, e.g. #556B2F.'))],
    )

    class Meta:
        ordering = ['name']
        verbose_name = _('color')
        verbose_name_plural = _('colors')

    def __str__(self):
        return self.name


class ProductQuerySet(models.QuerySet):
    """Reusable filters. Usage: Product.objects.active()"""

    def active(self):
        return self.filter(is_active=True)


class Product(TimeStampedModel):
    """One product, e.g. 'Atlas Trail Running Tee'."""

    category = models.ForeignKey(
        Category,
        on_delete=models.PROTECT,  # can't delete a category that still has products
        related_name='products',
        verbose_name=_('category'),
    )
    name = models.CharField(_('name'), max_length=150)
    slug = models.SlugField(_('slug'), max_length=170, unique=True, blank=True)
    description = models.TextField(_('description'), blank=True)
    # DecimalField, never FloatField, for money: floats make rounding errors
    price = models.DecimalField(
        _('price (MAD)'), max_digits=8, decimal_places=2,
        validators=[MinValueValidator(0)],
    )
    is_active = models.BooleanField(
        _('visible in store'), default=True,
        help_text=_('Uncheck to hide the product without deleting it.'),
    )
    is_featured = models.BooleanField(_('featured on home page'), default=False)

    # Rating summary, saved on the product so lists and "Top rated" sorting
    # don't have to count all reviews on every page. Kept up to date by
    # update_rating(), which runs each time a review is saved or deleted.
    rating_average = models.FloatField(_('average rating'), default=0, editable=False)
    rating_count = models.PositiveIntegerField(_('number of reviews'), default=0, editable=False)

    objects = ProductQuerySet.as_manager()

    class Meta:
        ordering = ['-created_at']  # newest first
        verbose_name = _('product')
        verbose_name_plural = _('products')

    def __str__(self):
        return self.name

    def save(self, *args, **kwargs):
        if not self.slug:
            self.slug = _unique_slug(self, 'product')
        super().save(*args, **kwargs)

    def get_absolute_url(self):
        # The product page URL; the page itself is built in step 3
        return reverse('catalog:product_detail', args=[self.slug])

    def update_rating(self):
        """Recalculate the average stars and the number of reviews."""
        stats = self.reviews.aggregate(average=models.Avg('rating'), count=models.Count('id'))
        self.rating_average = round(stats['average'] or 0, 2)
        self.rating_count = stats['count']
        # update_fields: only write these two columns
        self.save(update_fields=['rating_average', 'rating_count'])

    @property
    def main_image(self):
        """The first photo (lowest order), or None. Uses prefetched photos if loaded."""
        images = list(self.images.all())
        return images[0] if images else None

    @property
    def colors(self):
        """Unique colors of this product (uses prefetched variants if loaded)."""
        seen = {}
        for v in self.variants.all():
            seen.setdefault(v.color_id, v.color)
        return sorted(seen.values(), key=lambda c: c.name)

    @property
    def total_stock(self):
        return sum(v.stock for v in self.variants.all())

    @property
    def in_stock(self):
        return self.total_stock > 0


class ProductImage(models.Model):
    """A photo of a product. A product can have several."""

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,  # delete photos when the product is deleted
        related_name='images', verbose_name=_('product'),
    )
    # upload_to: files are saved in media/products/
    image = models.ImageField(_('image'), upload_to='products/')
    alt_text = models.CharField(
        _('description of the image'), max_length=200, blank=True,
        help_text=_('Short text for screen readers and SEO.'),
    )
    order = models.PositiveIntegerField(_('display order'), default=0)

    class Meta:
        ordering = ['order', 'id']
        verbose_name = _('product image')
        verbose_name_plural = _('product images')

    def __str__(self):
        return f'{self.product.name} #{self.order}'


class ProductVariant(models.Model):
    """
    One buyable version of a product: a size + a color, with its own stock.
    Example: "Trail Tee - M - Olive" has 12 in stock.
    """

    product = models.ForeignKey(
        Product, on_delete=models.CASCADE,
        related_name='variants', verbose_name=_('product'),
    )
    size = models.ForeignKey(Size, on_delete=models.PROTECT, verbose_name=_('size'))
    color = models.ForeignKey(Color, on_delete=models.PROTECT, verbose_name=_('color'))
    stock = models.PositiveIntegerField(_('stock'), default=0)

    class Meta:
        ordering = ['product', 'color__name', 'size__order']
        verbose_name = _('variant')
        verbose_name_plural = _('variants')
        constraints = [
            # The same product can't have "M - Olive" twice
            models.UniqueConstraint(
                fields=['product', 'size', 'color'], name='unique_variant',
            ),
        ]

    def __str__(self):
        return f'{self.product.name} - {self.size} - {self.color}'
