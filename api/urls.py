from django.urls import path, include
from rest_framework.routers import DefaultRouter
from drf_spectacular.views import SpectacularAPIView, SpectacularRedocView, SpectacularSwaggerView
from .views import SampleViewSet
from .monitoring import (
    health_check, system_metrics, tenant_metrics, 
    redis_metrics, database_metrics
)

# Router for tenant-specific URLs
router = DefaultRouter()
router.register(r'samples', SampleViewSet, basename='sample')

# Tenant-specific API Documentation URLs
tenant_docs_urls = [
    path('schema/', SpectacularAPIView.as_view(), name='tenant-schema'),
    path('docs/', SpectacularSwaggerView.as_view(url_name='tenant-schema'), name='tenant-swagger-ui'),
    path('redoc/', SpectacularRedocView.as_view(url_name='tenant-schema'), name='tenant-redoc'),
]

# Monitoring URLs
monitoring_urls = [
    path('health/', health_check, name='tenant-health'),
    path('metrics/', tenant_metrics, name='tenant-metrics'),
    path('metrics/system/', system_metrics, name='system-metrics'),
    path('metrics/redis/', redis_metrics, name='redis-metrics'),
    path('metrics/database/', database_metrics, name='database-metrics'),
]

urlpatterns = [
    # Monitoring endpoints
    path('monitoring/', include(monitoring_urls)),
    
    # API Documentation for tenant
    path('', include(tenant_docs_urls)),
    
    # Main tenant API
    path('', include(router.urls)),
]