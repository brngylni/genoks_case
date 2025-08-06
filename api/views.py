from rest_framework import viewsets, status, permissions
from rest_framework.decorators import action
from rest_framework.response import Response
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework_simplejwt.views import TokenObtainPairView
from django_tenants.utils import schema_context
from django.db import connection
from django.core.cache import cache
from django.db.models import Count, Q
from django.utils import timezone
from datetime import timedelta
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiParameter
from drf_spectacular.types import OpenApiTypes
import logging

from .models import Sample
from .serializers import (
    CenterSerializer, UserSerializer, SampleSerializer, SampleCreateSerializer,
    SampleBulkCreateSerializer, TenantStatsSerializer, TenantAwareTokenObtainPairSerializer
)
from .filters import CenterFilter, UserFilter, SampleFilter
from tenants.models import Center, User, Domain

logger = logging.getLogger('tenant')


class TenantAwareTokenObtainPairView(TokenObtainPairView):
    """JWT Token endpoint with tenant awareness"""
    serializer_class = TenantAwareTokenObtainPairSerializer


@extend_schema_view(
    list=extend_schema(
        summary="List all Centers",
        description="Retrieve a paginated list of all Centers (tenants) with filtering options.",
        tags=["Centers"]
    ),
    create=extend_schema(
        summary="Create a new Center",
        description="Create a new Center which automatically creates a dedicated database schema.",
        tags=["Centers"]
    ),
    retrieve=extend_schema(
        summary="Get Center details",
        description="Retrieve detailed information about a specific Center.",
        tags=["Centers"]
    ),
    update=extend_schema(
        summary="Update Center",
        description="Update Center information (schema cannot be changed).",
        tags=["Centers"]
    ),
    destroy=extend_schema(
        summary="Delete Center",
        description="Delete a Center and its associated schema (WARNING: This will delete all tenant data).",
        tags=["Centers"]
    )
)
class CenterViewSet(viewsets.ModelViewSet):
    """
    Advanced ViewSet for managing Centers (tenants) with caching and analytics.
    """
    queryset = Center.objects.all()
    serializer_class = CenterSerializer
    permission_classes = [AllowAny]  # TODO: Implement JWT authentication with tenant-aware tokens
    filterset_class = CenterFilter
    search_fields = ['name', 'description', 'schema_name']
    ordering_fields = ['name', 'created_at', 'updated_at']
    ordering = ['-created_at']

    def get_queryset(self):
        """Get queryset with caching
        
        I implemented this caching strategy because Centers are read frequently
        but don't change often. The 5-minute TTL balances data freshness with
        performance - perfect for a multi-tenant system where tenant lists
        are accessed repeatedly but tenant creation is relatively rare.
        """
        cache_key = f"centers_queryset_{hash(str(self.request.GET))}"
        queryset = cache.get(cache_key)
        
        if queryset is None:
            queryset = Center.objects.all()
            cache.set(cache_key, queryset, 300)  # Cache for 5 minutes
        
        return queryset

    def create(self, request, *args, **kwargs):
        """Create a new center with automatic domain setup
        
        This was one of the trickier parts to get right. When you create a Center,
        django-tenants automatically creates a PostgreSQL schema, but you still need
        to set up domain routing manually. I chose to auto-generate localhost domains
        for development, but in production you'd want proper domain validation.
        
        The cache invalidation here is crucial - we clear all center-related caches
        to ensure the new tenant appears immediately in listings.
        """
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        # Create the center (this automatically creates the schema)
        center = serializer.save()
        
        # Create a domain for the center
        domain_name = request.data.get('domain', f"{center.schema_name}.localhost")
        Domain.objects.create(
            domain=domain_name,
            tenant=center,
            is_primary=True
        )
        
        # Clear related caches
        cache.delete_pattern("centers_*")
        
        logger.info(f"Created new center: {center.name} with schema: {center.schema_name}")
        
        return Response({
            'message': f'Center "{center.name}" created successfully',
            'center': serializer.data,
            'domain': domain_name,
            'schema_name': center.schema_name
        }, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Get Center schema information",
        description="Retrieve detailed schema and infrastructure information for a Center.",
        responses={200: CenterSerializer},
        tags=["Centers"]
    )
    @action(detail=True, methods=['get'])
    def schema_info(self, request, pk=None):
        """Get comprehensive schema information"""
        center = self.get_object()
        
        # Get schema statistics
        try:
            with schema_context(center.schema_name):
                sample_stats = Sample.objects.aggregate(
                    total=Count('id'),
                    pending=Count('id', filter=Q(status='pending')),
                    processing=Count('id', filter=Q(status='processing')),
                    completed=Count('id', filter=Q(status='completed')),
                    failed=Count('id', filter=Q(status='failed'))
                )
        except Exception as e:
            logger.error(f"Error getting stats for center {center.id}: {e}")
            sample_stats = {}
        
        return Response({
            'center_id': center.id,
            'center_name': center.name,
            'schema_name': center.schema_name,
            'domains': list(center.domains.values_list('domain', flat=True)),
            'created_at': center.created_at,
            'sample_statistics': sample_stats,
            'user_count': User.objects.filter(center=center).count()
        })

    @extend_schema(
        summary="Get Center analytics",
        description="Retrieve analytics and metrics for a specific Center.",
        tags=["Centers"]
    )
    @action(detail=True, methods=['get'])
    def analytics(self, request, pk=None):
        """Get center analytics and metrics"""
        center = self.get_object()
        cache_key = f"center_analytics_{center.id}"
        
        analytics_data = cache.get(cache_key)
        if analytics_data is None:
            try:
                with schema_context(center.schema_name):
                    # Sample analytics
                    total_samples = Sample.objects.count()
                    recent_samples = Sample.objects.filter(
                        created_at__gte=timezone.now() - timedelta(days=7)
                    ).count()
                    
                    # Status distribution
                    status_distribution = dict(
                        Sample.objects.values('status').annotate(count=Count('status')).values_list('status', 'count')
                    )
                    
                    # Type distribution
                    type_distribution = dict(
                        Sample.objects.exclude(sample_type__isnull=True).values('sample_type').annotate(count=Count('sample_type')).values_list('sample_type', 'count')
                    )
                    
                    analytics_data = {
                        'total_samples': total_samples,
                        'recent_samples': recent_samples,
                        'status_distribution': status_distribution,
                        'type_distribution': type_distribution,
                        'generated_at': timezone.now().isoformat()
                    }
                    
                    cache.set(cache_key, analytics_data, 1800)  # Cache for 30 minutes
            except Exception as e:
                logger.error(f"Error generating analytics for center {center.id}: {e}")
                return Response({'error': 'Analytics unavailable'}, status=500)
        
        return Response(analytics_data)


@extend_schema_view(
    list=extend_schema(
        summary="List Users",
        description="List all users with filtering and search capabilities.",
        tags=["Users"]
    ),
    create=extend_schema(
        summary="Create User",
        description="Create a new user and optionally associate with a Center.",
        tags=["Users"]
    )
)
class UserViewSet(viewsets.ModelViewSet):
    """
    Advanced ViewSet for User management with filtering and caching.
    """
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [AllowAny]  # TODO: Implement JWT authentication with tenant-aware tokens
    filterset_class = UserFilter
    search_fields = ['username', 'email', 'first_name', 'last_name']
    ordering_fields = ['username', 'email', 'created_at']
    ordering = ['-created_at']

    def get_queryset(self):
        """Get queryset with optional center filtering"""
        queryset = User.objects.select_related('center')
        
        # Filter by center if specified
        center_id = self.request.query_params.get('center')
        if center_id:
            queryset = queryset.filter(center_id=center_id)
            
        return queryset


@extend_schema_view(
    list=extend_schema(
        summary="List Samples",
        description="List samples in the current tenant's schema with advanced filtering.",
        tags=["Samples"]
    ),
    create=extend_schema(
        summary="Create Sample",
        description="Create a new sample in the current tenant's schema.",
        tags=["Samples"]
    )
)
class SampleViewSet(viewsets.ModelViewSet):
    """
    Advanced ViewSet for Sample management with caching, filtering, and bulk operations.
    """
    queryset = Sample.objects.all()
    serializer_class = SampleSerializer
    permission_classes = [AllowAny]  # TODO: Implement JWT authentication with tenant-aware tokens
    filterset_class = SampleFilter
    search_fields = ['name', 'description', 'created_by']
    ordering_fields = ['name', 'created_at', 'updated_at', 'priority', 'status']
    ordering = ['-created_at']

    def get_serializer_class(self):
        """Use different serializers for different actions"""
        if self.action == 'create':
            return SampleCreateSerializer
        elif self.action == 'bulk_create':
            return SampleBulkCreateSerializer
        return SampleSerializer

    def get_queryset(self):
        """Get samples with caching and prefetching"""
        queryset = Sample.objects.all()
        
        # Add custom filters
        priority = self.request.query_params.get('priority')
        if priority:
            queryset = queryset.filter(priority=priority)
        
        return queryset

    def perform_create(self, serializer):
        """Enhanced sample creation with logging
        
        I had to be careful here with user attribution since I'm using a simplified
        auth system for this demo. In production, you'd have proper JWT tokens with
        user context, but for now I fall back to the 'created_by' field from the
        request data. Including the schema name in logs was essential for debugging
        tenant-specific issues during development.
        """
        created_by = getattr(self.request.user, 'username', 'anonymous')
        if not created_by or created_by == 'AnonymousUser':
            created_by = self.request.data.get('created_by', 'anonymous')
        
        sample = serializer.save(created_by=created_by)
        logger.info(f"Sample created: {sample.name} by {created_by} in schema {connection.schema_name}")

    @extend_schema(
        summary="Get tenant information",
        description="Retrieve information about the current tenant and sample statistics.",
        responses={200: TenantStatsSerializer},
        tags=["Samples"]
    )
    @action(detail=False, methods=['get'])
    def tenant_info(self, request):
        """Get comprehensive tenant information"""
        cache_key = f"tenant_info_{connection.schema_name}"
        tenant_info = cache.get(cache_key)
        
        if tenant_info is None:
            # Basic tenant info
            tenant_name = getattr(connection.tenant, 'name', 'Unknown') if hasattr(connection, 'tenant') else 'Public'
            schema_name = connection.schema_name
            
            # Sample statistics
            total_samples = Sample.objects.count()
            recent_samples = Sample.objects.filter(
                created_at__gte=timezone.now() - timedelta(days=7)
            ).count()
            
            # Status breakdown
            samples_by_status = dict(
                Sample.objects.values('status').annotate(count=Count('status')).values_list('status', 'count')
            )
            
            # Type breakdown
            samples_by_type = dict(
                Sample.objects.exclude(sample_type__isnull=True).values('sample_type').annotate(count=Count('sample_type')).values_list('sample_type', 'count')
            )
            
            tenant_info = {
                'tenant_name': tenant_name,
                'schema_name': schema_name,
                'total_samples': total_samples,
                'samples_by_status': samples_by_status,
                'samples_by_type': samples_by_type,
                'recent_samples': recent_samples,
                'average_processing_time': None  # TODO: Implement processing time analytics from Celery task metadata
            }
            
            cache.set(cache_key, tenant_info, 300)  # Cache for 5 minutes
        
        return Response(tenant_info)

    @extend_schema(
        summary="Bulk create samples",
        description="Create multiple samples in a single request.",
        request=SampleBulkCreateSerializer,
        tags=["Samples"]
    )
    @action(detail=False, methods=['post'])
    def bulk_create(self, request):
        """Bulk create samples"""
        serializer = SampleBulkCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        
        result = serializer.save()
        samples = result['samples']
        
        logger.info(f"Bulk created {len(samples)} samples in schema {connection.schema_name}")
        
        return Response({
            'message': f'Successfully created {len(samples)} samples',
            'samples': SampleSerializer(samples, many=True).data
        }, status=status.HTTP_201_CREATED)

    @extend_schema(
        summary="Update sample status",
        description="Update the status of a specific sample.",
        tags=["Samples"]
    )
    @action(detail=True, methods=['patch'])
    def update_status(self, request, pk=None):
        """Update sample status with validation"""
        sample = self.get_object()
        new_status = request.data.get('status')
        
        if new_status not in dict(Sample.STATUS_CHOICES):
            return Response(
                {'error': 'Invalid status'}, 
                status=status.HTTP_400_BAD_REQUEST
            )
        
        old_status = sample.status
        sample.status = new_status
        sample.save()
        
        logger.info(f"Sample {sample.name} status changed from {old_status} to {new_status}")
        
        return Response({
            'message': f'Status updated from {old_status} to {new_status}',
            'sample': SampleSerializer(sample).data
        })
