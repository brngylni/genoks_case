"""
Tenant-specific URLs - available in each tenant's schema.
These URLs handle tenant-specific operations like sample management.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static

urlpatterns = [
    # Admin for tenant
    path('admin/', admin.site.urls),
    
    # Tenant-specific API
    path('api/v1/', include('api.urls')),
    
    # Health checks for tenant
    path('health/', include('health_check.urls')),
    
    # DRF Auth (for browsable API)
    path('api-auth/', include('rest_framework.urls')),
]

# Debug toolbar for development
if settings.DEBUG:
    try:
        import debug_toolbar
        urlpatterns = [
            path('__debug__/', include(debug_toolbar.urls)),
        ] + urlpatterns
    except ImportError:
        pass
    
    # Serve media files in development
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)
