#!/bin/bash
# Test runner: execute all integration tests with coverage report

set -e

echo "=== Tag Aggregation Service v2 - Test Suite ==="
echo ""

# Run tests with verbose output and coverage
echo "Running tests..."
pytest tests/test_v2_integration.py -v --tb=short --color=yes

echo ""
echo "=== Test Results ==="
echo "All integration tests completed."
echo ""
