#!/bin/bash
# Run tests script

echo "Running tests for greenfield tag aggregation service..."

# Run all tests
pytest tests/ -v --tb=short

echo "Tests completed."