"""
A favorite = "this user saved this product". It's a simple link table:

    User 1 ──< many Favorite >── 1 Product
"""
from django.conf import settings
from django.db import models
from django.utils.translation import gettext_lazy as _


class Favorite(models.Model):
    # settings.AUTH_USER_MODEL = "the user model", the recommended way to point at users
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
        related_name='favorites', verbose_name=_('user'),
    )
    product = models.ForeignKey(
        'catalog.Product', on_delete=models.CASCADE,
        related_name='favorited_by', verbose_name=_('product'),
    )
    created_at = models.DateTimeField(_('saved at'), auto_now_add=True)

    class Meta:
        ordering = ['-created_at']  # last saved first
        verbose_name = _('favorite')
        verbose_name_plural = _('favorites')
        constraints = [
            # The database itself refuses saving the same product twice
            models.UniqueConstraint(fields=['user', 'product'], name='unique_favorite'),
        ]

    def __str__(self):
        return f'{self.user} ♥ {self.product}'
