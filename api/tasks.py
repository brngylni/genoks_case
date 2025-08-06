"""
Celery tasks for background processing
"""

from celery import shared_task
from django.core.cache import cache
from django.db import connection
from django_tenants.utils import schema_context
from django.utils import timezone
from datetime import timedelta
import logging

from .models import Sample
from tenants.models import Center

logger = logging.getLogger('tenant')


@shared_task(bind=True, max_retries=3)
def process_sample_analysis(self, sample_id, tenant_schema):
    """
    Background task to simulate sample analysis processing.
    
    This task demonstrates the key challenge of maintaining tenant context in
    Celery tasks. Since Celery tasks lose the HTTP request context, I had to
    explicitly pass the tenant_schema as a parameter and use schema_context()
    to switch to the right tenant database.
    
    The retry logic with exponential backoff was crucial for handling transient
    database issues that can happen in a multi-tenant environment where multiple
    tenants might be hitting the database simultaneously.
    """
    try:
        with schema_context(tenant_schema):
            sample = Sample.objects.get(id=sample_id)
            
            # Simulate processing time - in real world this would be actual analysis
            import time
            time.sleep(2)
            
            # Update sample status to indicate processing has begun
            sample.status = 'processing'
            sample.save()
            
            logger.info(f"Started processing sample {sample.name} in schema {tenant_schema}")
            
            # Simulate analysis completion
            time.sleep(3)
            
            sample.status = 'completed'
            sample.metadata = {
                **sample.metadata,
                'processed_at': timezone.now().isoformat(),
                'processing_duration': '5 seconds',
                'analysis_results': {
                    'quality_score': 95,
                    'contamination_level': 'low',
                    'batch_id': f'BATCH_{timezone.now().strftime("%Y%m%d_%H%M%S")}'
                }
            }
            sample.save()
            
            # Clear related caches
            cache.delete(f"tenant_info_{tenant_schema}")
            
            logger.info(f"Completed processing sample {sample.name} in schema {tenant_schema}")
            
            return f"Sample {sample.name} processed successfully"
            
    except Sample.DoesNotExist:
        logger.error(f"Sample {sample_id} not found in schema {tenant_schema}")
        raise
    except Exception as exc:
        logger.error(f"Error processing sample {sample_id}: {exc}")
        # Retry with exponential backoff
        raise self.retry(exc=exc, countdown=60 * (2 ** self.request.retries))


@shared_task
def generate_tenant_analytics(tenant_schema):
    """
    Background task to generate comprehensive tenant analytics
    """
    try:
        with schema_context(tenant_schema):
            # Generate detailed analytics
            analytics = {
                'generated_at': timezone.now().isoformat(),
                'total_samples': Sample.objects.count(),
                'samples_by_status': {},
                'samples_by_type': {},
                'samples_by_priority': {},
                'recent_activity': {},
                'quality_metrics': {}
            }
            
            # Status distribution
            from django.db.models import Count
            status_data = Sample.objects.values('status').annotate(count=Count('status'))
            analytics['samples_by_status'] = {item['status']: item['count'] for item in status_data}
            
            # Type distribution
            type_data = Sample.objects.exclude(sample_type__isnull=True).values('sample_type').annotate(count=Count('sample_type'))
            analytics['samples_by_type'] = {item['sample_type']: item['count'] for item in type_data}
            
            # Priority distribution
            priority_data = Sample.objects.values('priority').annotate(count=Count('priority'))
            analytics['samples_by_priority'] = {item['priority']: item['count'] for item in priority_data}
            
            # Recent activity (last 30 days)
            thirty_days_ago = timezone.now() - timedelta(days=30)
            recent_samples = Sample.objects.filter(created_at__gte=thirty_days_ago)
            
            analytics['recent_activity'] = {
                'new_samples': recent_samples.count(),
                'completed_samples': recent_samples.filter(status='completed').count(),
                'failed_samples': recent_samples.filter(status='failed').count(),
            }
            
            # Quality metrics
            completed_samples = Sample.objects.filter(status='completed')
            if completed_samples.exists():
                quality_scores = []
                for sample in completed_samples:
                    if 'analysis_results' in sample.metadata:
                        score = sample.metadata['analysis_results'].get('quality_score')
                        if score:
                            quality_scores.append(score)
                
                if quality_scores:
                    analytics['quality_metrics'] = {
                        'average_quality_score': sum(quality_scores) / len(quality_scores),
                        'samples_analyzed': len(quality_scores),
                        'high_quality_samples': len([s for s in quality_scores if s >= 90])
                    }
            
            # Cache the analytics for 1 hour
            cache.set(f"tenant_analytics_{tenant_schema}", analytics, 3600)
            
            logger.info(f"Generated analytics for tenant {tenant_schema}")
            return analytics
            
    except Exception as exc:
        logger.error(f"Error generating analytics for tenant {tenant_schema}: {exc}")
        raise


@shared_task
def cleanup_old_cache_keys():
    """
    Periodic task to clean up old cache keys
    """
    try:
        # This is a simplified cleanup - in production you'd want more sophisticated cache management
        patterns_to_clean = [
            'centers_queryset_*',
            'tenant_info_*',
            'center_analytics_*'
        ]
        
        cleaned_count = 0
        for pattern in patterns_to_clean:
            # Note: delete_pattern might not work with all Redis backends
            try:
                deleted = cache.delete_pattern(pattern)
                cleaned_count += deleted if deleted else 0
            except AttributeError:
                # Fallback for cache backends that don't support delete_pattern
                pass
        
        logger.info(f"Cleaned up {cleaned_count} cache keys")
        return f"Cleaned {cleaned_count} cache keys"
        
    except Exception as exc:
        logger.error(f"Error during cache cleanup: {exc}")
        raise


@shared_task
def generate_tenant_report(tenant_schema, report_type='summary'):
    """
    Generate comprehensive reports for tenants
    """
    try:
        with schema_context(tenant_schema):
            tenant = connection.tenant
            
            report = {
                'tenant_name': tenant.name,
                'schema_name': tenant_schema,
                'generated_at': timezone.now().isoformat(),
                'report_type': report_type,
                'data': {}
            }
            
            if report_type == 'summary':
                # Summary report
                report['data'] = {
                    'total_samples': Sample.objects.count(),
                    'pending_samples': Sample.objects.filter(status='pending').count(),
                    'processing_samples': Sample.objects.filter(status='processing').count(),
                    'completed_samples': Sample.objects.filter(status='completed').count(),
                    'failed_samples': Sample.objects.filter(status='failed').count(),
                    'high_priority_samples': Sample.objects.filter(priority__gte=3).count(),
                }
                
            elif report_type == 'detailed':
                # Detailed report with sample breakdown
                samples_data = []
                for sample in Sample.objects.all()[:100]:  # Limit to 100 for performance
                    samples_data.append({
                        'id': sample.id,
                        'name': sample.name,
                        'type': sample.sample_type,
                        'status': sample.status,
                        'priority': sample.priority,
                        'created_at': sample.created_at.isoformat(),
                        'age_days': (timezone.now() - sample.created_at).days
                    })
                
                report['data'] = {
                    'samples': samples_data,
                    'total_count': Sample.objects.count()
                }
            
            # Store report in cache for 24 hours
            cache.set(f"tenant_report_{tenant_schema}_{report_type}", report, 86400)
            
            logger.info(f"Generated {report_type} report for tenant {tenant_schema}")
            return report
            
    except Exception as exc:
        logger.error(f"Error generating report for tenant {tenant_schema}: {exc}")
        raise


@shared_task
def batch_update_sample_status(tenant_schema, sample_ids, new_status):
    """
    Batch update multiple samples status
    """
    try:
        with schema_context(tenant_schema):
            updated_count = 0
            errors = []
            
            for sample_id in sample_ids:
                try:
                    sample = Sample.objects.get(id=sample_id)
                    old_status = sample.status
                    sample.status = new_status
                    sample.save()
                    
                    logger.info(f"Updated sample {sample.name} from {old_status} to {new_status}")
                    updated_count += 1
                    
                except Sample.DoesNotExist:
                    errors.append(f"Sample {sample_id} not found")
                except Exception as e:
                    errors.append(f"Error updating sample {sample_id}: {str(e)}")
            
            # Clear related caches
            cache.delete(f"tenant_info_{tenant_schema}")
            
            result = {
                'updated_count': updated_count,
                'total_requested': len(sample_ids),
                'errors': errors
            }
            
            logger.info(f"Batch updated {updated_count} samples in schema {tenant_schema}")
            return result
            
    except Exception as exc:
        logger.error(f"Error in batch update for tenant {tenant_schema}: {exc}")
        raise