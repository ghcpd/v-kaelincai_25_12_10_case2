#!/bin/bash
# Run all projects and collect artifacts

echo "Running legacy and greenfield projects..."

# Run legacy tests
cd ../issue_project
echo "Running legacy tests..."
pytest tests/ -q --junitxml=../Shared/results/results_pre.json

# Run greenfield tests
cd ../grok-fast
echo "Running greenfield tests..."
pytest tests/ -q --junitxml=results/results_post.json

echo "Collecting artifacts..."
# Copy logs and results to Shared
cp logs/log_post.txt ../Shared/logs/
cp results/results_post.json ../Shared/results/

echo "All runs completed."