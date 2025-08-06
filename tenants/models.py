from django.db import models
from django_tenants.models import TenantMixin, DomainMixin


class Center(TenantMixin):
    """
    Tenant model representing a Center (organization/company).
    
    This inherits from TenantMixin, which provides:
    - schema_name field (auto-generated from name)
    - automatic schema creation/deletion
    - tenant-specific database routing
    
    Each Center gets its own PostgreSQL schema with complete data isolation.
    """
    name = models.CharField(max_length=100)
    description = models.TextField(blank=True, null=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # This triggers automatic schema creation when a Center is saved
    # Set to False if you want manual schema management
    auto_create_schema = True

    def __str__(self):
        return self.name

    class Meta:
        db_table = 'centers'


class Domain(DomainMixin):
    """
    Domain routing model for multi-tenant requests.
    
    This inherits from DomainMixin, which provides:
    - domain field (e.g., 'company1.myapp.com')
    - tenant foreign key (links to Center)
    - is_primary field (for multiple domains per tenant)
    
    The TenantMainMiddleware uses this to determine which tenant schema
    to use based on the request's HTTP Host header.
    """
    pass

    class Meta:
        db_table = 'domains'


class User(models.Model):
    """
    Shared User model that exists in the public schema.
    
    Design decision: Users are shared across tenants rather than isolated.
    This allows for cross-tenant user management and potential future
    features like users accessing multiple tenants.
    
    Alternative approach would be to have tenant-specific users by putting
    this model in TENANT_APPS, but I chose shared for flexibility.
    """
    username = models.CharField(max_length=150, unique=True)
    email = models.EmailField(unique=True)
    first_name = models.CharField(max_length=30, blank=True)
    last_name = models.CharField(max_length=30, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)
    
    # Optional association with a specific Center
    # null=True allows users to exist without being tied to a tenant
    center = models.ForeignKey(Center, on_delete=models.CASCADE, null=True, blank=True)

    def __str__(self):
        return self.username

    class Meta:
        db_table = 'users'
