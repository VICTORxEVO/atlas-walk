from django.urls import path

from . import views

app_name = 'orders'

urlpatterns = [
    path('checkout/', views.checkout, name='checkout'),
    path('checkout/success/', views.checkout_success, name='success'),
    path('checkout/pay/<int:pk>/', views.local_pay, name='local_pay'),
    path('checkout/cancel/<int:pk>/', views.checkout_cancel, name='cancel'),
    path('orders/', views.order_list, name='list'),
    path('orders/<int:pk>/', views.order_detail, name='detail'),
]
