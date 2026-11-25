"""
Signals = "when X happens, also run this function".

Each time a review is saved or deleted (from the site OR from the admin),
we recalculate the product's average stars. So the number can never be
out of date, whoever changes the reviews.
"""
from django.db.models.signals import post_delete, post_save
from django.dispatch import receiver

from catalog.models import Product

from .models import Review


@receiver([post_save, post_delete], sender=Review)
def refresh_product_rating(sender, instance, **kwargs):
    # The product may already be gone (deleting a product deletes its reviews)
    product = Product.objects.filter(pk=instance.product_id).first()
    if product:
        product.update_rating()
