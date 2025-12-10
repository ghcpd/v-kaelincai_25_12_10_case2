"""
Core aggregation logic for v2 API.

Ensures:
- Deterministic output (sorted)
- Accurate deduplication
- Performance tracing
"""
import hashlib
import time
from typing import List, Tuple


class TagAggregator:
    """Handles tag deduplication, sorting, and hashing."""

    @staticmethod
    def aggregate(tags: List[str]) -> Tuple[str, int, str, dict]:
        """
        Aggregate tags deterministically.
        
        Args:
            tags: List of tag strings
            
        Returns:
            Tuple of (tags_csv, unique_count, canonical_hash, trace_dict)
            
        Trace dict includes timing for dedup, sort, csv, hash operations.
        """
        trace = {}
        
        # Step 1: Deduplication
        start = time.time()
        unique_tags = set(tags)
        dedup_ms = (time.time() - start) * 1000
        trace["dedup_ms"] = dedup_ms
        
        # Step 2: Sorting (CRITICAL FOR DETERMINISM)
        start = time.time()
        sorted_tags = sorted(unique_tags)
        sort_ms = (time.time() - start) * 1000
        trace["sort_ms"] = sort_ms
        
        # Step 3: CSV encoding
        start = time.time()
        tags_csv = ",".join(sorted_tags)
        csv_ms = (time.time() - start) * 1000
        trace["csv_ms"] = csv_ms
        
        # Step 4: Canonical hash
        start = time.time()
        canonical_hash = TagAggregator.compute_hash(tags_csv)
        hash_ms = (time.time() - start) * 1000
        trace["hash_ms"] = hash_ms
        
        unique_count = len(unique_tags)
        
        return tags_csv, unique_count, canonical_hash, trace
    
    @staticmethod
    def compute_hash(tags_csv: str) -> str:
        """
        Compute SHA256 hash of CSV for cache validation.
        
        Args:
            tags_csv: Comma-separated tags string
            
        Returns:
            Hex SHA256 hash with 'sha256:' prefix
        """
        hash_obj = hashlib.sha256(tags_csv.encode('utf-8'))
        return f"sha256:{hash_obj.hexdigest()}"
    
    @staticmethod
    def compute_idempotency_key(tags: List[str]) -> str:
        """
        Compute canonical idempotency key from tags.
        
        Deterministic: same tags → same key, regardless of order or duplicates.
        
        Args:
            tags: List of tag strings
            
        Returns:
            SHA256 hash of sorted unique tags
        """
        unique_tags = sorted(set(tags))
        canonical_str = ",".join(unique_tags)
        hash_obj = hashlib.sha256(canonical_str.encode('utf-8'))
        return hash_obj.hexdigest()


# Example usage for testing
if __name__ == "__main__":
    # Test determinism
    tags1 = ["python", "fastapi", "testing", "api"]
    tags2 = ["fastapi", "python", "api", "testing"]  # Different order
    
    csv1, count1, hash1, trace1 = TagAggregator.aggregate(tags1)
    csv2, count2, hash2, trace2 = TagAggregator.aggregate(tags2)
    
    print(f"Tags 1: {tags1} → {csv1}")
    print(f"Tags 2: {tags2} → {csv2}")
    print(f"Identical? {csv1 == csv2}")  # Should be True
    print(f"Hash identical? {hash1 == hash2}")  # Should be True
    
    # Test idempotency key
    key1 = TagAggregator.compute_idempotency_key(tags1)
    key2 = TagAggregator.compute_idempotency_key(tags2)
    print(f"Idempotency key identical? {key1 == key2}")  # Should be True
