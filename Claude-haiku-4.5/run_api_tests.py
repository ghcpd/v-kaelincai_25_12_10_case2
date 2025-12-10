#!/usr/bin/env python3
"""
API Endpoint Test - Simple version with server management
"""

import subprocess
import time
import requests
import json
import sys
import os

def run_tests():
    # Set up environment
    cwd = "C:\\BugBash\\workSpace2\\Claude-haiku-4.5"
    env = os.environ.copy()
    env["PYTHONPATH"] = cwd
    
    # Start server
    print("Starting API server on 127.0.0.1:8000...")
    server_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "src.api_v2:app", "--host", "127.0.0.1", "--port", "8000"],
        cwd=cwd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        env=env
    )
    
    time.sleep(3)
    
    test_results = []
    
    try:
        # Test 1: Health Check
        print("\n" + "=" * 70)
        print("TEST 1: Health Check Endpoint")
        print("=" * 70)
        try:
            resp = requests.get("http://127.0.0.1:8000/v2/health", timeout=5)
            assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
            data = resp.json()
            assert data['status'] == 'healthy', "Expected status='healthy'"
            print(f"✅ PASS: Status={resp.status_code}, Health Status='{data['status']}'")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 2: Aggregate Simple
        print("\n" + "=" * 70)
        print("TEST 2: Aggregate Tags - Simple (No Duplicates)")
        print("=" * 70)
        try:
            payload = {"tags": ["zebra", "apple", "banana"]}
            resp = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
            assert resp.status_code == 200, f"Expected 200, got {resp.status_code}"
            data = resp.json()
            assert data['tags_csv'] == 'apple,banana,zebra', f"Expected 'apple,banana,zebra', got '{data['tags_csv']}'"
            assert data['unique_count'] == 3, f"Expected 3, got {data['unique_count']}"
            print(f"✅ PASS: Sorted Output='{data['tags_csv']}', Count={data['unique_count']}")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 3: Aggregate with Duplicates
        print("\n" + "=" * 70)
        print("TEST 3: Aggregate Tags - With Duplicates")
        print("=" * 70)
        try:
            payload = {"tags": ["apple", "zebra", "banana", "apple", "banana", "apple"]}
            resp = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
            assert resp.status_code == 200
            data = resp.json()
            assert data['tags_csv'] == 'apple,banana,zebra', f"Expected 'apple,banana,zebra', got '{data['tags_csv']}'"
            assert data['unique_count'] == 3, f"Expected 3 unique, got {data['unique_count']}"
            print(f"✅ PASS: Deduped & Sorted='{data['tags_csv']}', Unique Count={data['unique_count']}")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 4: Idempotency
        print("\n" + "=" * 70)
        print("TEST 4: Idempotency - 3x Identical Requests")
        print("=" * 70)
        try:
            payload = {"tags": ["delta", "charlie", "alpha", "bravo"]}
            outputs = []
            for i in range(3):
                resp = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
                assert resp.status_code == 200
                data = resp.json()
                outputs.append(data['tags_csv'])
                print(f"  Request {i+1}: {data['tags_csv']}")
            
            assert len(set(outputs)) == 1, f"Outputs differ: {outputs}"
            print(f"✅ PASS: All 3 requests produced identical output (deterministic)")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 5: Metrics
        print("\n" + "=" * 70)
        print("TEST 5: Metrics Endpoint")
        print("=" * 70)
        try:
            resp = requests.get("http://127.0.0.1:8000/v2/metrics", timeout=5)
            assert resp.status_code == 200
            data = resp.json()
            print(f"✅ PASS: Success={data['success_count']}, Error={data['error_count']}, P95={data['latencies']['p95']}ms")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 6: Audit Log
        print("\n" + "=" * 70)
        print("TEST 6: Audit Log Endpoint")
        print("=" * 70)
        try:
            resp = requests.get("http://127.0.0.1:8000/v2/audit-log?limit=5", timeout=5)
            assert resp.status_code == 200
            data = resp.json()
            assert 'entries' in data
            assert data['total_count'] > 0
            print(f"✅ PASS: Total entries={data['total_count']}, Showing last 2:")
            for entry in data['entries'][-2:]:
                print(f"    - Status={entry['status']}, Input={entry['input_tags_count']}, Output={entry['output_unique_count']}")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 7: Error Handling - Empty Tags
        print("\n" + "=" * 70)
        print("TEST 7: Error Handling - Empty Tags")
        print("=" * 70)
        try:
            resp = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json={"tags": []}, timeout=5)
            assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
            print(f"✅ PASS: Correctly rejected empty tags with status {resp.status_code}")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 8: Error Handling - Too Many Tags
        print("\n" + "=" * 70)
        print("TEST 8: Error Handling - Too Many Tags (>1000)")
        print("=" * 70)
        try:
            resp = requests.post(
                "http://127.0.0.1:8000/v2/aggregate-tags",
                json={"tags": [f"tag_{i}" for i in range(1001)]},
                timeout=5
            )
            assert resp.status_code == 400, f"Expected 400, got {resp.status_code}"
            print(f"✅ PASS: Correctly rejected >1000 tags with status {resp.status_code}")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 9: Determinism - Multiple Orders
        print("\n" + "=" * 70)
        print("TEST 9: Determinism - Same Request Multiple Times")
        print("=" * 70)
        try:
            payload = {"tags": ["z", "a", "m", "b", "a", "z"]}
            outputs = []
            for i in range(5):
                resp = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
                assert resp.status_code == 200
                outputs.append(resp.json()['tags_csv'])
            
            assert len(set(outputs)) == 1, f"Outputs vary: {outputs}"
            print(f"✅ PASS: 5x identical calls produced '{outputs[0]}'")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
        # Test 10: Response Schema
        print("\n" + "=" * 70)
        print("TEST 10: Response Schema Validation")
        print("=" * 70)
        try:
            resp = requests.post(
                "http://127.0.0.1:8000/v2/aggregate-tags",
                json={"tags": ["test"]},
                timeout=5
            )
            data = resp.json()
            required_fields = ['request_id', 'tags_csv', 'unique_count', 'canonical_hash', 'status', 'timestamp', 'processing_ms', 'traces', 'from_cache']
            missing = [f for f in required_fields if f not in data]
            assert not missing, f"Missing fields: {missing}"
            print(f"✅ PASS: All required fields present")
            print(f"    Fields: {', '.join(required_fields[:5])}... (+{len(required_fields)-5} more)")
            test_results.append(True)
        except Exception as e:
            print(f"❌ FAIL: {e}")
            test_results.append(False)
        
    finally:
        # Cleanup
        print("\n" + "=" * 70)
        print("Stopping server...")
        server_proc.terminate()
        try:
            server_proc.wait(timeout=5)
        except:
            server_proc.kill()
        
        # Summary
        passed = sum(test_results)
        total = len(test_results)
        print("=" * 70)
        print(f"SUMMARY: {passed}/{total} tests passed")
        print("=" * 70)
        
        if passed == total:
            print("\n🎉 ALL API ENDPOINT TESTS PASSED! 🎉\n")
            return 0
        else:
            print(f"\n⚠️  {total - passed} test(s) failed\n")
            return 1

if __name__ == "__main__":
    sys.exit(run_tests())
