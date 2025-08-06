from django.db import models
from django.contrib.auth.models import User


class Sample(models.Model):
    """
    Sample model that exists in each tenant's schema.
    
    This model is in TENANT_APPS, which means:
    - It gets created in every tenant schema (not the public schema)
    - Each tenant has completely isolated Sample data
    - Cross-tenant queries are impossible by design
    
    The model represents samples for analysis/processing in a medical/lab context.
    """
    STATUS_CHOICES = [
        ('pending', 'Pending'),
        ('processing', 'Processing'),
        ('completed', 'Completed'),
        ('failed', 'Failed'),
        ('archived', 'Archived'),
    ]
    
    SAMPLE_TYPES = [
        ('blood', 'Blood'),
        ('urine', 'Urine'),
        ('tissue', 'Tissue'),
        ('saliva', 'Saliva'),
        ('other', 'Other'),
    ]
    
    name = models.CharField(max_length=100, db_index=True)
    description = models.TextField(blank=True, null=True)
    sample_type = models.CharField(
        max_length=50, 
        choices=SAMPLE_TYPES,
        blank=True, 
        null=True,
        db_index=True
    )
    status = models.CharField(
        max_length=20,
        choices=STATUS_CHOICES,
        default='pending',
        db_index=True
    )
    created_by = models.CharField(max_length=150, blank=True, null=True, db_index=True)
    priority = models.IntegerField(default=1, help_text="1=Low, 2=Medium, 3=High, 4=Critical")
    tags = models.JSONField(default=list, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)
    updated_at = models.DateTimeField(auto_now=True)

    def __str__(self):
        return f"{self.name} - {self.status}"

    class Meta:
        db_table = 'samples'
        ordering = ['-created_at']
