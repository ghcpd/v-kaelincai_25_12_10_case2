#!/usr/bin/env python3
"""
API Endpoint Testing Script
Tests all v2 API endpoints with various scenarios
"""

import requests
import json
import time
import sys

def test_health_check():
    """Test: Health Check Endpoint"""
    print("\n" + "=" * 80)
    print("TEST 1: Health Check Endpoint (/v2/health)")
    print("=" * 80)
    try:
        response = requests.get("http://127.0.0.1:8000/v2/health", timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert result['status'] == 'healthy', "Expected status='healthy'"
        print("✅ PASS")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_aggregate_simple():
    """Test: Aggregate Tags - Simple Case"""
    print("\n" + "=" * 80)
    print("TEST 2: Aggregate Tags - Simple Case")
    print("=" * 80)
    try:
        payload = {"tags": ["zebra", "apple", "banana"]}
        response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
        print(f"Status Code: {response.status_code}")
        print(f"Request: {json.dumps(payload)}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert result['tags_csv'] == 'apple,banana,zebra', f"Expected sorted output, got {result['tags_csv']}"
        assert result['unique_count'] == 3, f"Expected 3 unique tags, got {result['unique_count']}"
        print("✅ PASS")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_aggregate_duplicates():
    """Test: Aggregate Tags - With Duplicates"""
    print("\n" + "=" * 80)
    print("TEST 3: Aggregate Tags - With Duplicates")
    print("=" * 80)
    try:
        payload = {"tags": ["apple", "apple", "zebra", "banana", "apple"]}
        response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
        print(f"Status Code: {response.status_code}")
        print(f"Request: {json.dumps(payload)}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert result['tags_csv'] == 'apple,banana,zebra', f"Expected dedup+sorted output, got {result['tags_csv']}"
        assert result['unique_count'] == 3, f"Expected 3 unique tags, got {result['unique_count']}"
        print("✅ PASS")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_idempotency():
    """Test: Idempotency - Same Request Multiple Times"""
    print("\n" + "=" * 80)
    print("TEST 4: Idempotency - Same Request 3 Times")
    print("=" * 80)
    try:
        payload = {"tags": ["delta", "charlie", "alpha", "bravo"]}
        responses = []
        for i in range(3):
            response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
            assert response.status_code == 200, f"Request {i+1}: Expected 200, got {response.status_code}"
            result = response.json()
            responses.append(result)
            print(f"  Request {i+1}: tags_csv={result['tags_csv']}, request_id={result['request_id']}")
        
        # Check if all responses have identical output (except request_id and timestamp)
        all_same_csv = all(r['tags_csv'] == responses[0]['tags_csv'] for r in responses)
        all_same_count = all(r['unique_count'] == responses[0]['unique_count'] for r in responses)
        all_same_hash = all(r['canonical_hash'] == responses[0]['canonical_hash'] for r in responses)
        
        assert all_same_csv and all_same_count and all_same_hash, "Responses differ - not idempotent"
        print("✅ PASS - All responses have identical output (deterministic)")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_metrics():
    """Test: Metrics Endpoint"""
    print("\n" + "=" * 80)
    print("TEST 5: Metrics Endpoint (/v2/metrics)")
    print("=" * 80)
    try:
        response = requests.get("http://127.0.0.1:8000/v2/metrics", timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert 'success_count' in result, "Missing success_count"
        assert 'error_count' in result, "Missing error_count"
        assert 'latencies' in result, "Missing latencies"
        print("✅ PASS")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_audit_log():
    """Test: Audit Log Endpoint"""
    print("\n" + "=" * 80)
    print("TEST 6: Audit Log Endpoint (/v2/audit-log)")
    print("=" * 80)
    try:
        response = requests.get("http://127.0.0.1:8000/v2/audit-log?limit=5", timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        entries = result.get('entries', [])
        print(f"Total entries in audit log: {result.get('total_count', 'N/A')}")
        print(f"Showing last 3 entries:")
        for entry in entries[-3:]:
            print(f"  - {entry.get('timestamp', 'N/A')}: {entry.get('status', 'N/A')} | Input: {entry.get('input_tags_count', 'N/A')} | Output: {entry.get('output_unique_count', 'N/A')}")
        assert response.status_code == 200, f"Expected 200, got {response.status_code}"
        assert 'entries' in result, "Missing entries field"
        print("✅ PASS")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_error_empty_tags():
    """Test: Error Handling - Empty Tags"""
    print("\n" + "=" * 80)
    print("TEST 7: Error Handling - Invalid Input (Empty Tags)")
    print("=" * 80)
    try:
        payload = {"tags": []}
        response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        assert 'error_code' in result, "Missing error_code"
        print("✅ PASS - Error handled correctly")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_error_too_many_tags():
    """Test: Error Handling - Too Many Tags"""
    print("\n" + "=" * 80)
    print("TEST 8: Error Handling - Too Many Tags (>1000)")
    print("=" * 80)
    try:
        payload = {"tags": [f"tag_{i}" for i in range(1001)]}
        response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 400, f"Expected 400, got {response.status_code}"
        print("✅ PASS - Error handled correctly")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_error_non_string_tags():
    """Test: Error Handling - Non-String Tags"""
    print("\n" + "=" * 80)
    print("TEST 9: Error Handling - Non-String Tags")
    print("=" * 80)
    try:
        payload = {"tags": ["valid", 123, "another"]}
        response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
        print(f"Status Code: {response.status_code}")
        result = response.json()
        print(f"Response: {json.dumps(result, indent=2)}")
        assert response.status_code == 400 or response.status_code == 422, f"Expected 400/422, got {response.status_code}"
        print("✅ PASS - Error handled correctly")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def test_determinism():
    """Test: Deterministic Output Across Multiple Runs"""
    print("\n" + "=" * 80)
    print("TEST 10: Deterministic Output - Multiple Random Orders")
    print("=" * 80)
    try:
        test_cases = [
            {"tags": ["z", "a", "m", "b"]},
            {"tags": ["python", "go", "rust", "java", "c++"]},
            {"tags": ["b", "a", "c", "a", "b", "c"]},
        ]
        
        for idx, payload in enumerate(test_cases):
            responses = []
            for _ in range(3):
                response = requests.post("http://127.0.0.1:8000/v2/aggregate-tags", json=payload, timeout=5)
                assert response.status_code == 200
                responses.append(response.json())
            
            # All should be identical
            csv_results = [r['tags_csv'] for r in responses]
            assert len(set(csv_results)) == 1, f"Case {idx}: Output differs across runs: {csv_results}"
            print(f"  Case {idx+1}: All 3 runs identical ✓ ({csv_results[0]})")
        
        print("✅ PASS - All outputs deterministic")
        return True
    except Exception as e:
        print(f"❌ FAIL: {e}")
        return False

def main():
    """Run all tests"""
    print("\n" + "█" * 80)
    print("█" + " " * 78 + "█")
    print("█" + "  TAG AGGREGATION SERVICE v2 - API ENDPOINT VALIDATION".center(78) + "█")
    print("█" + " " * 78 + "█")
    print("█" * 80)
    
    # Wait for server to be ready
    print("\nWaiting for server to be ready...")
    max_retries = 10
    for i in range(max_retries):
        try:
            requests.get("http://127.0.0.1:8000/v2/health", timeout=2)
            print("✓ Server is ready\n")
            break
        except:
            if i < max_retries - 1:
                time.sleep(1)
            else:
                print("✗ Server not responding after {0} seconds".format(max_retries))
                sys.exit(1)
    
    # Run all tests
    tests = [
        test_health_check,
        test_aggregate_simple,
        test_aggregate_duplicates,
        test_idempotency,
        test_metrics,
        test_audit_log,
        test_error_empty_tags,
        test_error_too_many_tags,
        test_error_non_string_tags,
        test_determinism,
    ]
    
    results = []
    for test_func in tests:
        results.append(test_func())
        time.sleep(0.5)  # Small delay between tests
    
    # Summary
    passed = sum(results)
    total = len(results)
    
    print("\n" + "=" * 80)
    print("TEST SUMMARY")
    print("=" * 80)
    print(f"Total Tests: {total}")
    print(f"Passed: {passed} ✅")
    print(f"Failed: {total - passed} ❌")
    print(f"Success Rate: {(passed/total)*100:.1f}%")
    print("=" * 80)
    
    if passed == total:
        print("\n🎉 ALL TESTS PASSED! 🎉\n")
        return 0
    else:
        print(f"\n⚠️  {total - passed} test(s) failed\n")
        return 1

if __name__ == "__main__":
    sys.exit(main())
