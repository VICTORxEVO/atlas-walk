"""
A review = stars (1 to 5) + a short text, written by a user about a product.
Each user can write ONE review per product (and edit it later).
"""
from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models
from django.utils.translation import gettext_lazy as _


class Review(models.Model):
    product = models.ForeignKey(
        'catalog.Product', on_delete=models.CASCADE,
        related_name='reviews', verbose_name=_('product'),
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='reviews', verbose_name=_('author'),
    )
    rating = models.PositiveSmallIntegerField(
        _('rating'), validators=[MinValueValidator(1), MaxValueValidator(5)],
    )
    title = models.CharField(_('title'), max_length=100, blank=True)
    body = models.TextField(_('review'), max_length=2000)
    created_at = models.DateTimeField(_('created at'), auto_now_add=True)
    updated_at = models.DateTimeField(_('updated at'), auto_now=True)

    class Meta:
        ordering = ['-created_at']
        verbose_name = _('review')
        verbose_name_plural = _('reviews')
        constraints = [
            models.UniqueConstraint(fields=['product', 'user'], name='one_review_per_user'),
            # The database also refuses 0 or 6 stars, even if the code had a bug
            models.CheckConstraint(condition=models.Q(rating__gte=1, rating__lte=5), name='rating_1_to_5'),
        ]

    def __str__(self):
        return f'{self.product} — {self.rating}★ by {self.user}'

    @property
    def author_name(self):
        """Public name: "Sara A." (first name + initial), never the email."""
        first = self.user.first_name or self.user.username.split('@')[0]
        last = self.user.last_name.strip()
        initial = f' {last[0]}.' if last else ''
        return first + initial
