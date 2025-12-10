#!/bin/bash
# Setup script: install dependencies and configure environment

set -e

echo "=== Tag Aggregation Service v2 Setup ==="
echo ""

# Step 1: Check Python version
echo "[1/4] Checking Python version..."
python --version
echo ""

# Step 2: Install dependencies
echo "[2/4] Installing dependencies..."
pip install -r requirements.txt
echo ""

# Step 3: Run tests
echo "[3/4] Running tests..."
pytest tests/ -v --tb=short
echo ""

# Step 4: Start service (optional)
echo "[4/4] Setup complete!"
echo ""
echo "To start the service, run:"
echo "  uvicorn src.api_v2:app --host 127.0.0.1 --port 8000 --reload"
echo ""
echo "To run tests again:"
echo "  pytest tests/ -v"
echo ""
