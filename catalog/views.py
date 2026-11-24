"""
Views = Python functions that answer a web request.
They get data from the database and pass it to a template (HTML).
"""
from django.shortcuts import get_object_or_404, render

from .models import Product


def product_detail(request, slug):
    # Find the product by its slug, or show a 404 "not found" page
    product = get_object_or_404(Product.objects.active(), slug=slug)
    return render(request, 'catalog/product_detail.html', {'product': product})
