#!/bin/bash
set -e

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
NC='\033[0m' # No Color

echo_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

echo_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

echo_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

# Wait for PostgreSQL to be ready
echo_info "Waiting for PostgreSQL..."
max_attempts=30
attempt=0
while ! pg_isready -h $DB_HOST -p $DB_PORT -U $DB_USER > /dev/null 2>&1; do
    attempt=$((attempt + 1))
    if [ $attempt -eq $max_attempts ]; then
        echo_error "PostgreSQL is not ready after $max_attempts attempts"
        exit 1
    fi
    sleep 2
done
echo_info "PostgreSQL is ready!"

# Wait for Redis to be ready
if [ ! -z "$REDIS_HOST" ]; then
    echo_info "Waiting for Redis..."
    max_attempts=30
    attempt=0
    while ! redis-cli -h $REDIS_HOST -p ${REDIS_PORT:-6379} ping > /dev/null 2>&1; do
        attempt=$((attempt + 1))
        if [ $attempt -eq $max_attempts ]; then
            echo_warn "Redis is not ready after $max_attempts attempts, continuing anyway"
            break
        fi
        sleep 2
    done
    echo_info "Redis is ready!"
fi

# Create log directory
mkdir -p /app/logs

# Only run migrations and setup for web service
if [ "${SERVICE_TYPE:-web}" = "web" ]; then
    # Run migrations for the public schema
    echo_info "Running public schema migrations..."
    python manage.py migrate_schemas --shared

    # Run initial tenant migrations to create tenant models in public schema
    echo_info "Running tenant model migrations in public schema..."
    python manage.py migrate_schemas --tenant || echo_warn "No existing tenants to migrate"

    # Create public tenant if it doesn't exist
    echo_info "Setting up public tenant..."
python manage.py shell << 'EOF'
import os
import django
from django.db import IntegrityError

# Setup Django
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tenant_project.settings')
django.setup()

from tenants.models import Center, Domain

try:
    # Check if public tenant exists
    public_tenant = Center.objects.filter(schema_name='public').first()
    if not public_tenant:
        # Create public tenant
        public_tenant = Center(
            schema_name='public',
            name='Public Tenant',
            description='System public tenant for shared resources'
        )
        public_tenant.save()
        print("✓ Public tenant created successfully")
    else:
        print("✓ Public tenant already exists")
    
    # Create domain for public tenant
    domain, created = Domain.objects.get_or_create(
        domain='localhost',
        defaults={
            'tenant': public_tenant,
            'is_primary': True
        }
    )
    if created:
        print("✓ Public domain created successfully")
    else:
        print("✓ Public domain already exists")
        
except Exception as e:
    print(f"✗ Error setting up public tenant: {e}")
    exit(1)
EOF

# Run any pending tenant migrations
echo_info "Running tenant schema migrations..."
python manage.py migrate_schemas --tenant || echo_warn "No tenant schemas to migrate"

# Create superuser if it doesn't exist
echo_info "Creating superuser if needed..."
python manage.py shell << 'EOF'
import os
from django.contrib.auth.models import User

username = os.getenv('DJANGO_SUPERUSER_USERNAME', 'admin')
email = os.getenv('DJANGO_SUPERUSER_EMAIL', 'admin@example.com')
password = os.getenv('DJANGO_SUPERUSER_PASSWORD', 'admin123')

if not User.objects.filter(username=username).exists():
    User.objects.create_superuser(username, email, password)
    print(f"✓ Superuser '{username}' created")
else:
    print(f"✓ Superuser '{username}' already exists")
EOF

# Collect static files
echo_info "Collecting static files..."
python manage.py collectstatic --noinput --clear

# Create periodic tasks if using Celery Beat
if command -v celery > /dev/null 2>&1; then
    echo_info "Setting up periodic tasks..."
    python manage.py shell << 'EOF'
from django_celery_beat.models import PeriodicTask, CrontabSchedule
import json

# Create cleanup task
cleanup_schedule, created = CrontabSchedule.objects.get_or_create(
    minute=0,
    hour=2,  # Run at 2 AM daily
    day_of_week='*',
    day_of_month='*',
    month_of_year='*',
)

cleanup_task, created = PeriodicTask.objects.get_or_create(
    name='Daily Cache Cleanup',
    defaults={
        'crontab': cleanup_schedule,
        'task': 'api.tasks.cleanup_old_cache_keys',
        'args': json.dumps([]),
        'kwargs': json.dumps({}),
        'enabled': True,
    }
)

if created:
    print("✓ Created periodic cleanup task")
else:
    print("✓ Periodic cleanup task already exists")

# Create analytics task
analytics_schedule, created = CrontabSchedule.objects.get_or_create(
    minute=0,
    hour='*/6',  # Run every 6 hours
    day_of_week='*',
    day_of_month='*',
    month_of_year='*',
)

analytics_task, created = PeriodicTask.objects.get_or_create(
    name='Generate Tenant Analytics',
    defaults={
        'crontab': analytics_schedule,
        'task': 'generate_all_tenant_analytics',
        'args': json.dumps([]),
        'kwargs': json.dumps({}),
        'enabled': True,
    }
)

if created:
    print("✓ Created periodic analytics task")
else:
    print("✓ Periodic analytics task already exists")
EOF
fi

# End web service setup
fi

# Start the appropriate service based on environment
SERVICE_TYPE=${SERVICE_TYPE:-web}

case $SERVICE_TYPE in
    "web")
        echo_info "Starting Django web server..."
        exec python manage.py runserver 0.0.0.0:8000
        ;;
    "worker")
        echo_info "Starting Celery worker..."
        exec celery -A tenant_project worker --loglevel=info --concurrency=4
        ;;
    "beat")
        echo_info "Starting Celery beat scheduler..."
        exec celery -A tenant_project beat --loglevel=info --scheduler django_celery_beat.schedulers:DatabaseScheduler
        ;;
    "flower")
        echo_info "Starting Flower monitoring..."
        exec celery -A tenant_project flower --port=5555
        ;;
    *)
        echo_info "Starting Django web server (default)..."
        exec python manage.py runserver 0.0.0.0:8000
        ;;
esac