"""
Advanced filtering for API endpoints
"""

import django_filters
from django_filters import rest_framework as filters
from .models import Sample
from tenants.models import Center, User


class CenterFilter(filters.FilterSet):
    """Advanced filtering for Centers"""
    name = django_filters.CharFilter(lookup_expr='icontains')
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    schema_name = django_filters.CharFilter(lookup_expr='icontains')
    
    class Meta:
        model = Center
        fields = ['name', 'schema_name', 'created_after', 'created_before']


class UserFilter(filters.FilterSet):
    """Advanced filtering for Users"""
    username = django_filters.CharFilter(lookup_expr='icontains')
    email = django_filters.CharFilter(lookup_expr='icontains')
    first_name = django_filters.CharFilter(lookup_expr='icontains')
    last_name = django_filters.CharFilter(lookup_expr='icontains')
    is_active = django_filters.BooleanFilter()
    center = django_filters.ModelChoiceFilter(queryset=Center.objects.all())
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    
    class Meta:
        model = User
        fields = ['username', 'email', 'first_name', 'last_name', 'is_active', 'center']


class SampleFilter(filters.FilterSet):
    """Advanced filtering for Samples"""
    name = django_filters.CharFilter(lookup_expr='icontains')
    description = django_filters.CharFilter(lookup_expr='icontains')
    sample_type = django_filters.CharFilter(lookup_expr='icontains')
    status = django_filters.ChoiceFilter(choices=Sample.STATUS_CHOICES)
    created_by = django_filters.CharFilter(lookup_expr='icontains')
    created_after = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='gte')
    created_before = django_filters.DateTimeFilter(field_name='created_at', lookup_expr='lte')
    
    # Advanced filters
    has_description = django_filters.BooleanFilter(method='filter_has_description')
    name_length = django_filters.NumberFilter(method='filter_name_length')
    
    class Meta:
        model = Sample
        fields = ['name', 'sample_type', 'status', 'created_by']
    
    def filter_has_description(self, queryset, name, value):
        """Filter samples that have or don't have descriptions"""
        if value:
            return queryset.exclude(description__isnull=True).exclude(description__exact='')
        return queryset.filter(description__isnull=True) | queryset.filter(description__exact='')
    
    def filter_name_length(self, queryset, name, value):
        """Filter samples by name length"""
        return queryset.extra(where=["LENGTH(name) = %s"], params=[value])