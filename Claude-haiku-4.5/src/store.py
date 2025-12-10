"""
Idempotency store for caching responses by idempotency key.

Supports:
- In-memory cache for development/testing
- Thread-safe operations
- TTL-based expiration (optional)
- Audit log append
"""
import json
from typing import Optional, Dict, List
from datetime import datetime, timedelta
from threading import Lock


class InMemoryStore:
    """In-memory idempotency cache with audit log."""
    
    def __init__(self, ttl_seconds: Optional[int] = 3600):
        """
        Initialize store.
        
        Args:
            ttl_seconds: Time-to-live for cached entries (None = no expiration)
        """
        self.ttl_seconds = ttl_seconds
        self._cache: Dict[str, tuple] = {}  # key → (response_dict, timestamp)
        self._audit_log: List[dict] = []
        self._lock = Lock()
    
    def get(self, key: str) -> Optional[dict]:
        """
        Retrieve cached response by key.
        
        Args:
            key: Idempotency key (hash)
            
        Returns:
            Cached response dict or None if not found/expired
        """
        with self._lock:
            if key not in self._cache:
                return None
            
            response_dict, stored_at = self._cache[key]
            
            # Check expiration
            if self.ttl_seconds:
                age = (datetime.utcnow() - stored_at).total_seconds()
                if age > self.ttl_seconds:
                    del self._cache[key]
                    return None
            
            return response_dict
    
    def set(self, key: str, response: dict) -> None:
        """
        Store response in cache by key.
        
        Args:
            key: Idempotency key (hash)
            response: Response dict to cache
        """
        with self._lock:
            self._cache[key] = (response, datetime.utcnow())
    
    def append_audit_log(self, entry: dict) -> None:
        """
        Append immutable audit log entry.
        
        Args:
            entry: Audit log entry dict
        """
        with self._lock:
            self._audit_log.append({
                **entry,
                "audit_log_timestamp": datetime.utcnow().isoformat()
            })
    
    def get_audit_log(self, limit: Optional[int] = None) -> List[dict]:
        """
        Retrieve audit log entries.
        
        Args:
            limit: Max entries to return (None = all)
            
        Returns:
            List of audit log entries
        """
        with self._lock:
            if limit:
                return self._audit_log[-limit:]
            return self._audit_log.copy()
    
    def clear_expired(self) -> int:
        """
        Remove expired entries from cache.
        
        Returns:
            Number of entries removed
        """
        if not self.ttl_seconds:
            return 0
        
        with self._lock:
            now = datetime.utcnow()
            expired_keys = [
                k for k, (_, stored_at) in self._cache.items()
                if (now - stored_at).total_seconds() > self.ttl_seconds
            ]
            for k in expired_keys:
                del self._cache[k]
            return len(expired_keys)
    
    def get_stats(self) -> dict:
        """
        Get cache statistics.
        
        Returns:
            Dict with cache size, audit log size, etc.
        """
        with self._lock:
            return {
                "cache_size": len(self._cache),
                "audit_log_size": len(self._audit_log),
                "ttl_seconds": self.ttl_seconds
            }
    
    def reset(self) -> None:
        """Clear cache and audit log."""
        with self._lock:
            self._cache.clear()
            self._audit_log.clear()


# Global store instance (for simplicity; in production use dependency injection)
_global_store = None

def get_store() -> InMemoryStore:
    """Get global store instance."""
    global _global_store
    if _global_store is None:
        _global_store = InMemoryStore()
    return _global_store

def reset_store() -> None:
    """Reset global store (for testing)."""
    global _global_store
    if _global_store:
        _global_store.reset()
