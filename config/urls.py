"""
URL configuration = the "map" of the website.
Each path() says: "when someone visits this address, run this code".
"""
from django.conf import settings
from django.conf.urls.i18n import i18n_patterns
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path
from django.views.generic import TemplateView

# URLs that do NOT need a language prefix
urlpatterns = [
    # Used by the language switcher (EN / FR / AR) to change language
    path('i18n/', include('django.conf.urls.i18n')),
]

# URLs that get a language prefix: /en/..., /fr/..., /ar/...
urlpatterns += i18n_patterns(
    path('admin/', admin.site.urls),
    path('', include('catalog.urls')),
    # Temporary home page; we replace it with the real store soon
    path('', TemplateView.as_view(template_name='home.html'), name='home'),
)

# In development, let Django serve uploaded product photos
if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
