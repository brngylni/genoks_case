# Production Deployment Guide

A practical guide for deploying the multi-tenant Django system to production environments.

## 🎯 Pre-Deployment Checklist

### Security Configuration
```bash
# Set strong secrets
SECRET_KEY=your-256-bit-secret-key-here
DEBUG=False
ALLOWED_HOSTS=yourdomain.com,www.yourdomain.com

# Database credentials
DB_PASSWORD=strong-database-password
REDIS_PASSWORD=strong-redis-password
```

### Environment Variables
```bash
# Core settings
DEBUG=False
SECRET_KEY=production-secret-key
ALLOWED_HOSTS=yourdomain.com

# Database
DB_HOST=your-postgres-server
DB_NAME=multitenant_production
DB_USER=django_user
DB_PASSWORD=secure-password

# Redis
REDIS_HOST=your-redis-server
REDIS_PASSWORD=redis-password

# Celery
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=db+postgresql://user:pass@db/celery_results
```

## 🐳 Docker Production Deployment

### 1. Production Docker Compose
Create `docker-compose.prod.yml`:

```yaml
version: '3.8'

services:
  web:
    build: .
    environment:
      - DEBUG=False
      - SECRET_KEY=${SECRET_KEY}
      - DB_HOST=db
      - REDIS_HOST=redis
    volumes:
      - static_volume:/app/staticfiles
      - media_volume:/app/media
    depends_on:
      db:
        condition: service_healthy
      redis:
        condition: service_healthy

  nginx:
    image: nginx:alpine
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./nginx.prod.conf:/etc/nginx/nginx.conf
      - static_volume:/app/staticfiles
      - ./ssl:/etc/nginx/ssl  # SSL certificates
    depends_on:
      - web

  db:
    image: postgres:15
    environment:
      - POSTGRES_DB=${DB_NAME}
      - POSTGRES_USER=${DB_USER}
      - POSTGRES_PASSWORD=${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./backup:/backup  # For database backups

volumes:
  postgres_data:
  static_volume:
  media_volume:
```

### 2. Production Nginx Configuration
```nginx
upstream django {
    server web:8000;
}

server {
    listen 80;
    server_name yourdomain.com;
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name yourdomain.com *.yourdomain.com;

    ssl_certificate /etc/nginx/ssl/cert.pem;
    ssl_certificate_key /etc/nginx/ssl/key.pem;

    # Rate limiting per tenant
    limit_req_zone $http_host zone=per_tenant:10m rate=10r/s;
    limit_req zone=per_tenant burst=20 nodelay;

    location / {
        proxy_pass http://django;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header Host $host;
        proxy_redirect off;
    }

    location /static/ {
        alias /app/staticfiles/;
        expires 30d;
        add_header Cache-Control "public, no-transform";
    }
}
```

### 3. Deployment Script
```bash
#!/bin/bash
# deploy.sh

set -e

echo "🚀 Starting production deployment..."

# Pull latest code
git pull origin main

# Build and start services
docker-compose -f docker-compose.prod.yml down
docker-compose -f docker-compose.prod.yml up --build -d

# Run migrations
docker-compose -f docker-compose.prod.yml exec web python manage.py migrate_schemas --shared
docker-compose -f docker-compose.prod.yml exec web python manage.py migrate_schemas --tenant

# Collect static files
docker-compose -f docker-compose.prod.yml exec web python manage.py collectstatic --noinput

# Check health
docker-compose -f docker-compose.prod.yml exec web python manage.py check --deploy

echo "✅ Deployment complete!"
echo "🔍 Check status: docker-compose -f docker-compose.prod.yml ps"
```

## ☁️ Cloud Platform Deployment

### AWS ECS with RDS and ElastiCache
```yaml
# docker-compose.aws.yml
version: '3.8'
services:
  web:
    image: your-ecr-repo/multitenant-app:latest
    environment:
      - DB_HOST=${RDS_ENDPOINT}
      - REDIS_HOST=${ELASTICACHE_ENDPOINT}
      - SECRET_KEY=${SECRET_KEY}
    ports:
      - "8000:8000"
```

### Google Cloud Run
```dockerfile
# Cloud Run optimized Dockerfile
FROM python:3.11-slim

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY . .

# Cloud Run expects to bind to $PORT
CMD exec gunicorn tenant_project.wsgi:application --bind 0.0.0.0:$PORT --workers 2
```

### Kubernetes Deployment
```yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: multitenant-api
spec:
  replicas: 3
  selector:
    matchLabels:
      app: multitenant-api
  template:
    metadata:
      labels:
        app: multitenant-api
    spec:
      containers:
      - name: web
        image: your-registry/multitenant-app:latest
        ports:
        - containerPort: 8000
        env:
        - name: DEBUG
          value: "False"
        - name: SECRET_KEY
          valueFrom:
            secretKeyRef:
              name: django-secrets
              key: secret-key
---
apiVersion: v1
kind: Service
metadata:
  name: multitenant-service
spec:
  selector:
    app: multitenant-api
  ports:
  - port: 80
    targetPort: 8000
  type: LoadBalancer
```

## 📊 Monitoring & Observability

### 1. Health Check Configuration
```python
# settings/production.py
HEALTH_CHECK_PROVIDERS = {
    'database': 'health_check.backends.database.DatabaseBackend',
    'cache': 'health_check.backends.cache.CacheBackend',
    'celery': 'health_check.backends.celery.CeleryHealthCheck',
}
```

### 2. Logging Configuration
```python
LOGGING = {
    'version': 1,
    'disable_existing_loggers': False,
    'formatters': {
        'verbose': {
            'format': '{levelname} {asctime} {module} {process:d} {thread:d} {message}',
            'style': '{',
        },
    },
    'handlers': {
        'file': {
            'level': 'INFO',
            'class': 'logging.FileHandler',
            'filename': '/var/log/django/multitenant.log',
            'formatter': 'verbose',
        },
        'tenant': {
            'level': 'INFO',
            'class': 'logging.FileHandler', 
            'filename': '/var/log/django/tenant-operations.log',
            'formatter': 'verbose',
        },
    },
    'loggers': {
        'django': {
            'handlers': ['file'],
            'level': 'INFO',
            'propagate': True,
        },
        'tenant': {
            'handlers': ['tenant'],
            'level': 'INFO',
            'propagate': False,
        },
    },
}
```

### 3. Prometheus Metrics
```python
# Add to requirements.txt
# django-prometheus==2.3.1

# In settings.py
INSTALLED_APPS += ['django_prometheus']

MIDDLEWARE = [
    'django_prometheus.middleware.PrometheusBeforeMiddleware',
    # ... existing middleware ...
    'django_prometheus.middleware.PrometheusAfterMiddleware',
]

# Database monitoring
DATABASES['default']['ENGINE'] = 'django_prometheus.db.backends.postgresql'
```

## 🔒 Security Hardening

### 1. Environment Security
```python
# settings/production.py
SECURE_BROWSER_XSS_FILTER = True
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_HSTS_SECONDS = 31536000
SECURE_HSTS_INCLUDE_SUBDOMAINS = True
SECURE_HSTS_PRELOAD = True
SECURE_SSL_REDIRECT = True
SESSION_COOKIE_SECURE = True
CSRF_COOKIE_SECURE = True
```

### 2. Database Security
```sql
-- Create dedicated database user
CREATE USER django_app WITH PASSWORD 'secure-password';
GRANT CONNECT ON DATABASE multitenant_production TO django_app;
GRANT USAGE ON SCHEMA public TO django_app;
GRANT CREATE ON SCHEMA public TO django_app;

-- Row Level Security (if needed)
ALTER TABLE samples ENABLE ROW LEVEL SECURITY;
```

### 3. Redis Security
```bash
# redis.conf
requirepass your-redis-password
bind 127.0.0.1
protected-mode yes
port 6379
```

## 📈 Scaling Considerations

### 1. Horizontal Scaling
```yaml
# docker-compose.scale.yml
version: '3.8'
services:
  web:
    scale: 3
  celery_worker:
    scale: 4
  celery_beat:
    scale: 1  # Only one beat scheduler needed
```

### 2. Database Scaling
```python
# settings/production.py
DATABASES = {
    'default': {
        'ENGINE': 'django_tenants.postgresql_backend',
        # ... primary database settings ...
    },
    'read_replica': {
        'ENGINE': 'django_tenants.postgresql_backend', 
        # ... read replica settings ...
    }
}

DATABASE_ROUTERS = ['path.to.ReadWriteRouter']
```

### 3. Cache Scaling
```python
# Redis Cluster configuration
CACHES = {
    'default': {
        'BACKEND': 'django_redis.cache.RedisCache',
        'LOCATION': [
            'redis://redis-node1:6379/0',
            'redis://redis-node2:6379/0',
            'redis://redis-node3:6379/0',
        ],
        'OPTIONS': {
            'CLIENT_CLASS': 'django_redis.client.ShardClient',
        }
    }
}
```

## 🔄 Backup & Recovery

### 1. Database Backup
```bash
#!/bin/bash
# backup-db.sh

DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_DIR="/backup"

# Full database backup
docker-compose exec db pg_dump -U postgres multitenant_production > $BACKUP_DIR/full_backup_$DATE.sql

# Per-tenant backup
docker-compose exec web python manage.py dumpdata --schema=acme_medical > $BACKUP_DIR/acme_medical_$DATE.json

# Compress and upload to S3 (optional)
gzip $BACKUP_DIR/full_backup_$DATE.sql
aws s3 cp $BACKUP_DIR/full_backup_$DATE.sql.gz s3://your-backup-bucket/
```

### 2. Disaster Recovery
```bash
#!/bin/bash
# restore-db.sh

BACKUP_FILE=$1

# Stop services
docker-compose -f docker-compose.prod.yml down

# Restore database
docker-compose -f docker-compose.prod.yml up -d db
docker-compose exec db psql -U postgres -d multitenant_production < $BACKUP_FILE

# Start services
docker-compose -f docker-compose.prod.yml up -d
```

## 🚦 Deployment Verification

### 1. Health Checks
```bash
# System health
curl https://yourdomain.com/health/

# Database connectivity
curl https://yourdomain.com/health/database/

# Cache connectivity  
curl https://yourdomain.com/health/cache/

# Celery workers
curl https://yourdomain.com/health/celery/
```

### 2. Tenant Verification
```bash
# Create test tenant
curl -X POST https://yourdomain.com/api/v1/centers/ \
  -H "Content-Type: application/json" \
  -d '{"name": "Test Center", "domain": "test.yourdomain.com"}'

# Test tenant isolation
curl -H "Host: test.yourdomain.com" https://yourdomain.com/api/v1/samples/
```

### 3. Load Testing
```bash
# Install Apache Bench
sudo apt-get install apache2-utils

# Basic load test
ab -n 1000 -c 10 -H "Host: tenant1.yourdomain.com" https://yourdomain.com/api/v1/samples/

# Multi-tenant load test
./scripts/multi-tenant-load-test.sh
```

## 📞 Production Support

### Common Issues & Solutions

**Issue**: Tenant schema not found
```bash
# Solution: Run tenant migrations
docker-compose exec web python manage.py migrate_schemas --tenant
```

**Issue**: Cache keys collision
```bash
# Solution: Clear tenant-specific cache
docker-compose exec web python manage.py shell -c "
from api.cache import tenant_cache
tenant_cache.clear_tenant_cache()
"
```

**Issue**: Celery tasks stuck
```bash  
# Solution: Restart Celery workers
docker-compose restart celery_worker celery_beat
```

### Monitoring Commands
```bash
# Monitor container health
docker-compose ps

# Check logs
docker-compose logs web
docker-compose logs celery_worker

# Database connections
docker-compose exec db psql -U postgres -c "SELECT * FROM pg_stat_activity;"

# Redis memory usage
docker-compose exec redis redis-cli info memory
```

---

*This deployment guide covers the essential aspects of running the multi-tenant Django system in production. Adapt the configurations based on your specific infrastructure requirements and security policies.*