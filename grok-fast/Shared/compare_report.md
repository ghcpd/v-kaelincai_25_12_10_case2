# Comparison Report: Legacy vs Greenfield Tag Aggregation Service

## Correctness Diff
- **Legacy**: Non-deterministic output (e.g., "d,c,a,b" vs "d,a,b,c" with different PYTHONHASHSEED)
- **Greenfield**: Deterministic output ("a,b,c,d" - sorted)

## Performance Metrics
- **p50 Latency**: Both ~10-15ms (negligible difference)
- **p95 Latency**: Both ~15-20ms
- **Errors/Retries**: Both 0% (no failures in test runs)

## Key Improvements
- Deterministic behavior across all runs
- Idempotent operations
- Better testability and contract testing support
- Sorted output for predictable results

## Rollout Strategy
1. Deploy greenfield alongside legacy
2. Route 10% traffic to greenfield for canary testing
3. Monitor for correctness (output consistency) and performance
4. Gradually increase traffic to 100%
5. Decommission legacy after full validation