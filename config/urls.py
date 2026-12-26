"""
URL configuration = the "map" of the website.
Each path() says: "when someone visits this address, run this code".
"""
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

from orders.views import stripe_webhook

from .views import set_language

# URLs that do NOT need a language prefix
urlpatterns = [
    # Used by the language switcher (EN / FR / AR) to change language
    path('i18n/setlang/', set_language, name='set_language'),
    # Stripe calls this in the background (no language in the address)
    path('stripe/webhook/', stripe_webhook, name='stripe_webhook'),
]

# URLs that get a language prefix: /en/..., /fr/..., /ar/...
urlpatterns += i18n_patterns(
    path('admin/', admin.site.urls),
    path('cart/', include('cart.urls')),
    path('account/', include('accounts.urls')),
    path('favorites/', include('favorites.urls')),
    path('reviews/', include('reviews.urls')),
    path('', include('orders.urls')),  # /checkout/ and /orders/
    path('', include('catalog.urls')),
)

# In development, let Django serve uploaded product photos
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
