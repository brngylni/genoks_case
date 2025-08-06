"""
Monitoring and health check utilities for the multi-tenant API
"""

from django.http import JsonResponse
from django.db import connection
from django.core.cache import cache
from django.utils import timezone
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from django_tenants.utils import schema_context
import redis
import psutil
import logging
from datetime import timedelta

from .models import Sample
from tenants.models import Center
from .cache import tenant_cache

logger = logging.getLogger('tenant')


@api_view(['GET'])
@permission_classes([AllowAny])
def health_check(request):
    """
    Comprehensive health check endpoint
    """
    health_status = {
        'status': 'healthy',
        'timestamp': timezone.now().isoformat(),
        'checks': {},
        'tenant_info': {},
        'system_info': {}
    }
    
    # Database check
    try:
        connection.cursor().execute('SELECT 1')
        health_status['checks']['database'] = {
            'status': 'healthy',
            'schema': connection.schema_name
        }
    except Exception as e:
        health_status['checks']['database'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    # Cache check
    try:
        test_key = 'health_check_test'
        cache.set(test_key, 'test_value', 30)
        cached_value = cache.get(test_key)
        cache.delete(test_key)
        
        if cached_value == 'test_value':
            health_status['checks']['cache'] = {'status': 'healthy'}
        else:
            health_status['checks']['cache'] = {
                'status': 'unhealthy',
                'error': 'Cache read/write test failed'
            }
            health_status['status'] = 'unhealthy'
    except Exception as e:
        health_status['checks']['cache'] = {
            'status': 'unhealthy',
            'error': str(e)
        }
        health_status['status'] = 'unhealthy'
    
    # Tenant-specific checks
    schema_name = connection.schema_name
    if schema_name != 'public':
        try:
            sample_count = Sample.objects.count()
            health_status['tenant_info'] = {
                'schema_name': schema_name,
                'sample_count': sample_count,
                'tenant_cache_working': bool(tenant_cache.get('health_test'))
            }
            
            # Test tenant cache
            tenant_cache.set('health_test', 'ok', 60)
            
        except Exception as e:
            health_status['tenant_info'] = {
                'schema_name': schema_name,
                'error': str(e)
            }
            health_status['status'] = 'unhealthy'
    
    # System info
    try:
        health_status['system_info'] = {
            'cpu_percent': psutil.cpu_percent(interval=0.1),
            'memory_percent': psutil.virtual_memory().percent,
            'disk_percent': psutil.disk_usage('/').percent
        }
    except Exception as e:
        health_status['system_info'] = {'error': str(e)}
    
    status_code = 200 if health_status['status'] == 'healthy' else 503
    return JsonResponse(health_status, status=status_code)


@api_view(['GET'])
@permission_classes([AllowAny])
def system_metrics(request):
    """
    Detailed system metrics endpoint
    """
    try:
        # CPU metrics
        cpu_metrics = {
            'usage_percent': psutil.cpu_percent(interval=1),
            'count': psutil.cpu_count(),
            'load_average': list(psutil.getloadavg()) if hasattr(psutil, 'getloadavg') else None
        }
        
        # Memory metrics
        memory = psutil.virtual_memory()
        memory_metrics = {
            'total': memory.total,
            'available': memory.available,
            'percent': memory.percent,
            'used': memory.used,
            'free': memory.free
        }
        
        # Disk metrics
        disk = psutil.disk_usage('/')
        disk_metrics = {
            'total': disk.total,
            'used': disk.used,
            'free': disk.free,
            'percent': (disk.used / disk.total) * 100
        }
        
        # Network metrics (if available)
        try:
            net_io = psutil.net_io_counters()
            network_metrics = {
                'bytes_sent': net_io.bytes_sent,
                'bytes_recv': net_io.bytes_recv,
                'packets_sent': net_io.packets_sent,
                'packets_recv': net_io.packets_recv
            }
        except:
            network_metrics = {'error': 'Network metrics unavailable'}
        
        return Response({
            'timestamp': timezone.now().isoformat(),
            'cpu': cpu_metrics,
            'memory': memory_metrics,
            'disk': disk_metrics,
            'network': network_metrics
        })
        
    except Exception as e:
        logger.error(f"Error getting system metrics: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([AllowAny])
def tenant_metrics(request):
    """
    Tenant-specific metrics endpoint
    """
    schema_name = connection.schema_name
    
    try:
        if schema_name == 'public':
            # Public schema metrics
            metrics = {
                'schema_name': 'public',
                'type': 'public_schema',
                'centers_count': Center.objects.count(),
                'active_centers': Center.objects.count(),  # All are active for now
                'total_domains': sum(center.domains.count() for center in Center.objects.all())
            }
        else:
            # Tenant schema metrics
            tenant = connection.tenant
            
            # Basic counts
            total_samples = Sample.objects.count()
            recent_samples = Sample.objects.filter(
                created_at__gte=timezone.now() - timedelta(days=7)
            ).count()
            
            # Status distribution
            status_counts = {}
            for status, _ in Sample.STATUS_CHOICES:
                status_counts[status] = Sample.objects.filter(status=status).count()
            
            # Type distribution
            type_counts = {}
            for sample_type, _ in Sample.SAMPLE_TYPES:
                type_counts[sample_type] = Sample.objects.filter(sample_type=sample_type).count()
            
            # Priority distribution
            priority_counts = {
                'low': Sample.objects.filter(priority=1).count(),
                'medium': Sample.objects.filter(priority=2).count(),
                'high': Sample.objects.filter(priority=3).count(),
                'critical': Sample.objects.filter(priority=4).count(),
            }
            
            metrics = {
                'schema_name': schema_name,
                'tenant_name': tenant.name,
                'type': 'tenant_schema',
                'total_samples': total_samples,
                'recent_samples': recent_samples,
                'status_distribution': status_counts,
                'type_distribution': type_counts,
                'priority_distribution': priority_counts,
                'cache_hits': tenant_cache.get('cache_hits', 0),
                'cache_misses': tenant_cache.get('cache_misses', 0)
            }
        
        return Response({
            'timestamp': timezone.now().isoformat(),
            'metrics': metrics
        })
        
    except Exception as e:
        logger.error(f"Error getting tenant metrics for {schema_name}: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([AllowAny])
def redis_metrics(request):
    """
    Redis-specific metrics endpoint
    """
    try:
        # Get Redis connection info from Django cache
        from django.core.cache.backends.redis import RedisCache
        
        cache_backend = cache._cache
        if isinstance(cache_backend, RedisCache):
            redis_client = cache_backend.get_master_client()
            
            # Get Redis info
            redis_info = redis_client.info()
            
            metrics = {
                'redis_version': redis_info.get('redis_version'),
                'connected_clients': redis_info.get('connected_clients'),
                'used_memory': redis_info.get('used_memory'),
                'used_memory_human': redis_info.get('used_memory_human'),
                'total_system_memory': redis_info.get('total_system_memory'),
                'keyspace_hits': redis_info.get('keyspace_hits'),
                'keyspace_misses': redis_info.get('keyspace_misses'),
                'instantaneous_ops_per_sec': redis_info.get('instantaneous_ops_per_sec'),
                'uptime_in_seconds': redis_info.get('uptime_in_seconds')
            }
            
            # Calculate hit ratio
            hits = redis_info.get('keyspace_hits', 0)
            misses = redis_info.get('keyspace_misses', 0)
            total_requests = hits + misses
            hit_ratio = (hits / total_requests * 100) if total_requests > 0 else 0
            
            metrics['hit_ratio_percent'] = round(hit_ratio, 2)
            
            return Response({
                'timestamp': timezone.now().isoformat(),
                'redis_metrics': metrics
            })
        else:
            return Response({'error': 'Redis cache backend not configured'}, status=400)
            
    except Exception as e:
        logger.error(f"Error getting Redis metrics: {e}")
        return Response({'error': str(e)}, status=500)


@api_view(['GET'])
@permission_classes([AllowAny])
def database_metrics(request):
    """
    Database-specific metrics endpoint
    """
    try:
        schema_name = connection.schema_name
        
        with connection.cursor() as cursor:
            # Get database size
            cursor.execute("""
                SELECT pg_size_pretty(pg_database_size(current_database())) as db_size,
                       pg_database_size(current_database()) as db_size_bytes
            """)
            db_size_info = cursor.fetchone()
            
            # Get schema size
            cursor.execute("""
                SELECT schemaname, 
                       sum(pg_total_relation_size(schemaname||'.'||tablename)) as size_bytes
                FROM pg_tables 
                WHERE schemaname = %s
                GROUP BY schemaname
            """, [schema_name])
            schema_size_info = cursor.fetchone()
            
            # Get table info for current schema
            cursor.execute("""
                SELECT tablename, 
                       pg_size_pretty(pg_total_relation_size(schemaname||'.'||tablename)) as size,
                       pg_total_relation_size(schemaname||'.'||tablename) as size_bytes
                FROM pg_tables 
                WHERE schemaname = %s
                ORDER BY pg_total_relation_size(schemaname||'.'||tablename) DESC
            """, [schema_name])
            table_info = cursor.fetchall()
            
            # Get connection count
            cursor.execute("""
                SELECT count(*) as active_connections
                FROM pg_stat_activity 
                WHERE state = 'active'
            """)
            connection_count = cursor.fetchone()[0]
        
        metrics = {
            'schema_name': schema_name,
            'database_size': db_size_info[0] if db_size_info else 'Unknown',
            'database_size_bytes': db_size_info[1] if db_size_info else 0,
            'schema_size_bytes': schema_size_info[1] if schema_size_info else 0,
            'active_connections': connection_count,
            'tables': [
                {
                    'name': table[0],
                    'size': table[1],
                    'size_bytes': table[2]
                } for table in table_info
            ]
        }
        
        return Response({
            'timestamp': timezone.now().isoformat(),
            'database_metrics': metrics
        })
        
    except Exception as e:
        logger.error(f"Error getting database metrics: {e}")
        return Response({'error': str(e)}, status=500)