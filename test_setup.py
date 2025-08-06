#!/usr/bin/env python3
"""
Test script to verify Django setup without running the server.
This script checks the configuration and model definitions.
"""

import os
import sys
import django
from django.conf import settings

# Add the project root to Python path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Set up Django environment
os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'tenant_project.settings')

try:
    django.setup()
    print("✅ Django setup successful!")
    
    # Test imports
    from tenants.models import Center, Domain, User
    from api.models import Sample
    from api.serializers import CenterSerializer, UserSerializer, SampleSerializer
    from api.views import CenterViewSet, UserViewSet, SampleViewSet
    
    print("✅ All models and views imported successfully!")
    
    # Check settings
    print(f"✅ Database engine: {settings.DATABASES['default']['ENGINE']}")
    print(f"✅ Tenant model: {settings.TENANT_MODEL}")
    print(f"✅ Domain model: {settings.TENANT_DOMAIN_MODEL}")
    
    # Check apps
    shared_apps = getattr(settings, 'SHARED_APPS', [])
    tenant_apps = getattr(settings, 'TENANT_APPS', [])
    
    print(f"✅ Shared apps count: {len(shared_apps)}")
    print(f"✅ Tenant apps count: {len(tenant_apps)}")
    
    print("\n🎉 Multi-tenant Django setup is configured correctly!")
    print("\nNext steps:")
    print("1. Set up PostgreSQL database")
    print("2. Run: docker-compose up --build")
    print("3. Test the API endpoints as described in README.md")
    
except ImportError as e:
    print(f"❌ Import error: {e}")
    sys.exit(1)
except Exception as e:
    print(f"❌ Setup error: {e}")
    sys.exit(1)