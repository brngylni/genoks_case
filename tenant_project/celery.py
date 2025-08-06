"""
Celery configuration for the multi-tenant project
"""

import os
from celery import Celery
from django.conf import settings

# Set the default Django settings module for the 'celery' program.
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tenant_project.settings')

app = Celery('multitenant_api')

# Using a string here means the worker doesn't have to serialize
# the configuration object to child processes.
app.config_from_object('django.conf:settings', namespace='CELERY')

# Load task modules from all registered Django apps.
app.autodiscover_tasks()

# Celery Beat Schedule for periodic tasks
app.conf.beat_schedule = {
    'cleanup-cache-keys': {
        'task': 'api.tasks.cleanup_old_cache_keys',
        'schedule': 3600.0,  # Run every hour
    },
    'generate-analytics': {
        'task': 'generate_all_tenant_analytics',
        'schedule': 1800.0,  # Run every 30 minutes
    },
}

app.conf.timezone = 'UTC'


@app.task(bind=True)
def debug_task(self):
    """Debug task for testing Celery"""
    print(f'Request: {self.request!r}')


@app.task
def generate_all_tenant_analytics():
    """Generate analytics for all tenants"""
    from tenants.models import Center
    from api.tasks import generate_tenant_analytics
    
    for center in Center.objects.all():
        if center.schema_name != 'public':
            generate_tenant_analytics.delay(center.schema_name)