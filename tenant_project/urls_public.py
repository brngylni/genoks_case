"""
Public schema URLs - available in the public schema.
These URLs handle tenant management, authentication, and public user operations.
"""
from django.contrib import admin
from django.urls import path, include
from django.conf import settings
from django.conf.urls.static import static
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView

from api.views import CenterViewSet, UserViewSet, TenantAwareTokenObtainPairView

# Router for public APIs
router = DefaultRouter()
router.register(r'centers', CenterViewSet, basename='center')
router.register(r'users', UserViewSet, basename='user')

# API Documentation URLs
api_docs_urls = [
    path('schema/', SpectacularAPIView.as_view(), name='schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='schema'), name='swagger-ui'),
    path('redoc/', SpectacularRedocView.as_view(url_name='schema'), name='redoc'),
]

# Authentication URLs
auth_urls = [
    path('token/', TenantAwareTokenObtainPairView.as_view(), name='token_obtain_pair'),
    path('token/refresh/', TokenRefreshView.as_view(), name='token_refresh'),
]

urlpatterns = [
    # Admin
    path('admin/', admin.site.urls),
    
    # API Documentation
    path('api/v1/', include(api_docs_urls)),
    
    # Authentication
    path('api/v1/auth/', include(auth_urls)),
    
    # Main API
    path('api/v1/', include(router.urls)),
    
    # Health checks
    path('health/', include('health_check.urls')),
    
    # DRF Auth (for browsable API)
    path('api-auth/', include('rest_framework.urls')),
]

# Debug toolbar for development
if settings.DEBUG:
    import debug_toolbar
    urlpatterns = [
        path('__debug__/', include(debug_toolbar.urls)),
    ] + urlpatterns
    
    # Serve media files in development
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)
    urlpatterns += static(settings.STATIC_URL, document_root=settings.STATIC_ROOT)