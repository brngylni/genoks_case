"""
Tenant-aware caching utilities with Redis namespacing
"""

from django.core.cache import cache
from django.db import connection
from django.conf import settings
import hashlib
import json
from typing import Any, Optional


class TenantCache:
    """
    Tenant-aware cache wrapper that automatically namespaces cache keys by tenant.
    
    This was probably my most important design decision for preventing cache poisoning
    between tenants. Every cache key gets prefixed with 'tenant:{schema_name}:' so
    that tenant A's cached data can never be accessed by tenant B. It's transparent
    to the application code but provides iron-clad tenant isolation.
    
    I considered using separate Redis databases per tenant but that would have been
    overkill and harder to manage. This namespacing approach gives us the security
    we need with much simpler operations and monitoring.
    """
    
    def __init__(self, cache_alias='default'):
        self.cache_alias = cache_alias
        self._cache = cache
    
    def _get_tenant_prefix(self) -> str:
        """Get the tenant-specific cache prefix"""
        schema_name = getattr(connection, 'schema_name', 'public')
        return f"tenant:{schema_name}"
    
    def _make_key(self, key: str) -> str:
        """Create a tenant-namespaced cache key
        
        This is the heart of the tenant isolation system. Every cache key becomes
        something like 'tenant:acme_medical:sample_list' or 'tenant:beta_clinic:user_stats'.
        
        I chose this prefix format because:
        1. It's human-readable in Redis monitoring tools
        2. It supports pattern-based cache invalidation
        3. It makes debugging tenant-specific cache issues much easier
        4. It's impossible to accidentally access another tenant's data
        """
        tenant_prefix = self._get_tenant_prefix()
        return f"{tenant_prefix}:{key}"
    
    def get(self, key: str, default=None) -> Any:
        """Get a value from the tenant-specific cache"""
        namespaced_key = self._make_key(key)
        return self._cache.get(namespaced_key, default)
    
    def set(self, key: str, value: Any, timeout: Optional[int] = None) -> bool:
        """Set a value in the tenant-specific cache"""
        namespaced_key = self._make_key(key)
        return self._cache.set(namespaced_key, value, timeout)
    
    def delete(self, key: str) -> bool:
        """Delete a key from the tenant-specific cache"""
        namespaced_key = self._make_key(key)
        return self._cache.delete(namespaced_key)
    
    def get_or_set(self, key: str, default_func, timeout: Optional[int] = None) -> Any:
        """Get a value or set it if it doesn't exist"""
        value = self.get(key)
        if value is None:
            value = default_func() if callable(default_func) else default_func
            self.set(key, value, timeout)
        return value
    
    def increment(self, key: str, delta: int = 1) -> int:
        """Increment a numeric value in cache"""
        namespaced_key = self._make_key(key)
        try:
            return self._cache.incr(namespaced_key, delta)
        except ValueError:
            # Key doesn't exist, set it to delta
            self.set(key, delta)
            return delta
    
    def decrement(self, key: str, delta: int = 1) -> int:
        """Decrement a numeric value in cache"""
        namespaced_key = self._make_key(key)
        try:
            return self._cache.decr(namespaced_key, delta)
        except ValueError:
            # Key doesn't exist, set it to -delta
            self.set(key, -delta)
            return -delta
    
    def get_many(self, keys: list) -> dict:
        """Get multiple values from cache"""
        namespaced_keys = {self._make_key(key): key for key in keys}
        cached_values = self._cache.get_many(list(namespaced_keys.keys()))
        
        # Map back to original keys
        result = {}
        for namespaced_key, value in cached_values.items():
            original_key = namespaced_keys[namespaced_key]
            result[original_key] = value
        
        return result
    
    def set_many(self, data: dict, timeout: Optional[int] = None) -> list:
        """Set multiple values in cache"""
        namespaced_data = {
            self._make_key(key): value 
            for key, value in data.items()
        }
        return self._cache.set_many(namespaced_data, timeout)
    
    def delete_many(self, keys: list) -> None:
        """Delete multiple keys from cache"""
        namespaced_keys = [self._make_key(key) for key in keys]
        return self._cache.delete_many(namespaced_keys)
    
    def clear_tenant_cache(self) -> None:
        """Clear all cache entries for the current tenant"""
        tenant_prefix = self._get_tenant_prefix()
        try:
            # This requires django-redis with Redis backend
            self._cache.delete_pattern(f"{tenant_prefix}:*")
        except AttributeError:
            # Fallback for cache backends that don't support delete_pattern
            pass


class CacheKeyBuilder:
    """
    Utility class for building consistent cache keys
    """
    
    @staticmethod
    def sample_key(sample_id: int) -> str:
        """Build cache key for sample data"""
        return f"sample:{sample_id}"
    
    @staticmethod
    def sample_list_key(**filters) -> str:
        """Build cache key for sample list with filters"""
        filter_hash = hashlib.md5(
            json.dumps(filters, sort_keys=True).encode()
        ).hexdigest()[:8]
        return f"samples:list:{filter_hash}"
    
    @staticmethod
    def tenant_stats_key() -> str:
        """Build cache key for tenant statistics"""
        return "stats:tenant"
    
    @staticmethod
    def user_sample_count_key(username: str) -> str:
        """Build cache key for user's sample count"""
        return f"user:{username}:sample_count"
    
    @staticmethod
    def analytics_key(report_type: str = 'summary') -> str:
        """Build cache key for analytics data"""
        return f"analytics:{report_type}"


class TenantCacheManager:
    """
    High-level cache manager for tenant-specific operations
    """
    
    def __init__(self):
        self.cache = TenantCache()
        self.keys = CacheKeyBuilder()
    
    def cache_sample_list(self, samples_data: list, filters: dict, timeout: int = 300) -> None:
        """Cache a list of samples with filters"""
        cache_key = self.keys.sample_list_key(**filters)
        self.cache.set(cache_key, samples_data, timeout)
    
    def get_cached_sample_list(self, filters: dict) -> Optional[list]:
        """Get cached sample list"""
        cache_key = self.keys.sample_list_key(**filters)
        return self.cache.get(cache_key)
    
    def invalidate_sample_caches(self, sample_id: Optional[int] = None) -> None:
        """Invalidate sample-related caches"""
        keys_to_delete = [
            self.keys.tenant_stats_key(),
            self.keys.analytics_key('summary'),
            self.keys.analytics_key('detailed'),
        ]
        
        if sample_id:
            keys_to_delete.append(self.keys.sample_key(sample_id))
        
        self.cache.delete_many(keys_to_delete)
        
        # Also try to clear any sample list caches
        # In a real implementation, you might want to track these keys
        try:
            tenant_prefix = self.cache._get_tenant_prefix()
            self.cache._cache.delete_pattern(f"{tenant_prefix}:samples:list:*")
        except AttributeError:
            pass
    
    def cache_user_stats(self, username: str, stats: dict, timeout: int = 600) -> None:
        """Cache user statistics"""
        cache_key = f"user:{username}:stats"
        self.cache.set(cache_key, stats, timeout)
    
    def get_user_stats(self, username: str) -> Optional[dict]:
        """Get cached user statistics"""
        cache_key = f"user:{username}:stats"
        return self.cache.get(cache_key)
    
    def cache_tenant_analytics(self, analytics_data: dict, timeout: int = 1800) -> None:
        """Cache tenant analytics data"""
        cache_key = self.keys.analytics_key('summary')
        self.cache.set(cache_key, analytics_data, timeout)
    
    def get_tenant_analytics(self) -> Optional[dict]:
        """Get cached tenant analytics"""
        cache_key = self.keys.analytics_key('summary')
        return self.cache.get(cache_key)


# Singleton instances for easy import
tenant_cache = TenantCache()
cache_manager = TenantCacheManager()