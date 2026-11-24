from django.urls import path

from . import views

# app_name lets us write 'catalog:product_detail' to avoid name clashes
app_name = 'catalog'

urlpatterns = [
    path('product/<slug:slug>/', views.product_detail, name='product_detail'),
]
