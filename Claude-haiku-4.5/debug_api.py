#!/usr/bin/env python3
"""
Debug API Response Schema
"""

import subprocess
import time
import requests
import json
import sys
import os

def debug_api():
    # Set up environment
    cwd = "C:\\BugBash\\workSpace2\\Claude-haiku-4.5"
    env = os.environ.copy()
    env["PYTHONPATH"] = cwd
    
    # Start server
    print("Starting API server...")
    server_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "src.api_v2:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=cwd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env
    )
    
    time.sleep(3)
    
    try:
        # Get actual response
        resp = requests.post(
            "http://127.0.0.1:8000/v2/aggregate-tags",
            json={"tags": ["test", "example"]},
            timeout=5
        )
        
        print("Response Status:", resp.status_code)
        print("\nFull Response JSON:")
        print(json.dumps(resp.json(), indent=2))
        
        print("\nMetrics Response:")
        resp = requests.get("http://127.0.0.1:8000/v2/metrics", timeout=5)
        print(json.dumps(resp.json(), indent=2))
        
        print("\nAudit Log Response:")
        resp = requests.get("http://127.0.0.1:8000/v2/audit-log", timeout=5)
        print(json.dumps(resp.json(), indent=2))
        
    finally:
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except:
            server_proc.kill()

if __name__ == "__main__":
    debug_api()
