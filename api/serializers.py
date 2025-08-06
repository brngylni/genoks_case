from rest_framework import serializers
from rest_framework_simplejwt.serializers import TokenObtainPairSerializer
from drf_spectacular.utils import extend_schema_field
from drf_spectacular.types import OpenApiTypes
from .models import Sample
from tenants.models import Center, User
from django.contrib.auth.models import User as AuthUser


class TenantAwareTokenObtainPairSerializer(TokenObtainPairSerializer):
    """JWT Token serializer with tenant information"""
    tenant_domain = serializers.CharField(write_only=True, required=False)
    
    @classmethod
    def get_token(cls, user):
        token = super().get_token(user)
        
        # Add custom claims
        token['username'] = user.username
        token['email'] = getattr(user, 'email', '')
        
        return token
    
    def validate(self, attrs):
        data = super().validate(attrs)
        
        # Add tenant information if available
        tenant_domain = attrs.get('tenant_domain')
        if tenant_domain:
            data['tenant_domain'] = tenant_domain
        
        return data


class CenterSerializer(serializers.ModelSerializer):
    """Serializer for Center (tenant) model with advanced features"""
    sample_count = serializers.SerializerMethodField()
    domain_names = serializers.SerializerMethodField()
    user_count = serializers.SerializerMethodField()
    
    class Meta:
        model = Center
        fields = [
            'id', 'schema_name', 'name', 'description', 'created_at', 'updated_at',
            'sample_count', 'domain_names', 'user_count'
        ]
        read_only_fields = ['id', 'schema_name', 'created_at', 'updated_at']
        extra_kwargs = {
            'name': {'help_text': 'Name of the center/organization'},
            'description': {'help_text': 'Optional description of the center'}
        }

    @extend_schema_field(OpenApiTypes.INT)
    def get_sample_count(self, obj):
        """Get the number of samples in this tenant's schema"""
        try:
            from django_tenants.utils import schema_context
            with schema_context(obj.schema_name):
                return Sample.objects.count()
        except:
            return 0
    
    @extend_schema_field(OpenApiTypes.OBJECT)
    def get_domain_names(self, obj):
        """Get all domains associated with this center"""
        return list(obj.domains.values_list('domain', flat=True))
    
    @extend_schema_field(OpenApiTypes.INT)
    def get_user_count(self, obj):
        """Get the number of users associated with this center"""
        return User.objects.filter(center=obj).count()

    def create(self, validated_data):
        # Auto-generate schema_name based on name
        name = validated_data['name']
        schema_name = name.lower().replace(' ', '_').replace('-', '_')
        # Remove special characters
        import re
        schema_name = re.sub(r'[^a-z0-9_]', '', schema_name)
        
        # Ensure uniqueness
        base_schema = schema_name
        counter = 1
        while Center.objects.filter(schema_name=schema_name).exists():
            schema_name = f"{base_schema}_{counter}"
            counter += 1
        
        validated_data['schema_name'] = schema_name
        return super().create(validated_data)


class UserSerializer(serializers.ModelSerializer):
    """Serializer for User model (public schema) with advanced features"""
    center_name = serializers.CharField(source='center.name', read_only=True)
    center_schema = serializers.CharField(source='center.schema_name', read_only=True)
    full_name = serializers.SerializerMethodField()
    
    class Meta:
        model = User
        fields = [
            'id', 'username', 'email', 'first_name', 'last_name', 'full_name',
            'is_active', 'center', 'center_name', 'center_schema', 
            'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
        extra_kwargs = {
            'username': {'help_text': 'Unique username for the user'},
            'email': {'help_text': 'User email address'},
            'center': {'help_text': 'Center/tenant this user belongs to'}
        }
    
    @extend_schema_field(OpenApiTypes.STR)
    def get_full_name(self, obj):
        """Get user's full name"""
        return f"{obj.first_name} {obj.last_name}".strip()


class SampleSerializer(serializers.ModelSerializer):
    """Serializer for Sample model (tenant-specific) with advanced features"""
    status_display = serializers.CharField(source='get_status_display', read_only=True)
    sample_type_display = serializers.CharField(source='get_sample_type_display', read_only=True)
    age_days = serializers.SerializerMethodField()
    
    class Meta:
        model = Sample
        fields = [
            'id', 'name', 'description', 'sample_type', 'sample_type_display',
            'status', 'status_display', 'priority', 'tags', 'metadata',
            'created_by', 'age_days', 'created_at', 'updated_at'
        ]
        read_only_fields = ['id', 'created_at', 'updated_at']
        extra_kwargs = {
            'name': {'help_text': 'Name/identifier for the sample'},
            'sample_type': {'help_text': 'Type of biological sample'},
            'status': {'help_text': 'Current processing status'},
            'priority': {'help_text': '1=Low, 2=Medium, 3=High, 4=Critical'},
            'tags': {'help_text': 'List of tags for categorization'},
            'metadata': {'help_text': 'Additional metadata as JSON object'}
        }
    
    @extend_schema_field(OpenApiTypes.INT)
    def get_age_days(self, obj):
        """Calculate sample age in days"""
        from datetime import datetime
        from django.utils import timezone
        if obj.created_at:
            return (timezone.now() - obj.created_at).days
        return 0


class SampleCreateSerializer(SampleSerializer):
    """Specialized serializer for creating samples"""
    
    def validate_name(self, value):
        """Ensure sample name is unique within tenant"""
        if Sample.objects.filter(name=value).exists():
            raise serializers.ValidationError("Sample with this name already exists in this center.")
        return value
    
    def validate_priority(self, value):
        """Validate priority range"""
        if value not in [1, 2, 3, 4]:
            raise serializers.ValidationError("Priority must be between 1 and 4.")
        return value


class SampleBulkCreateSerializer(serializers.Serializer):
    """Serializer for bulk sample creation"""
    samples = SampleCreateSerializer(many=True)
    
    def create(self, validated_data):
        samples_data = validated_data['samples']
        samples = []
        for sample_data in samples_data:
            sample = Sample.objects.create(**sample_data)
            samples.append(sample)
        return {'samples': samples}


class TenantStatsSerializer(serializers.Serializer):
    """Serializer for tenant statistics"""
    tenant_name = serializers.CharField()
    schema_name = serializers.CharField()
    total_samples = serializers.IntegerField()
    samples_by_status = serializers.DictField()
    samples_by_type = serializers.DictField()
    recent_samples = serializers.IntegerField()
    average_processing_time = serializers.FloatField(allow_null=True)