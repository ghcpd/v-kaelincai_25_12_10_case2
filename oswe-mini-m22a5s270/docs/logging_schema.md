Structured logging schema

Fields:
- request_id: UUID (always present)
- path: string
- input: JSON object (sensitive fields masked)
- output: JSON object
- timestamp: ISO8601
- level: INFO/WARN/ERROR

Masking rule: keys named 'token' or 'password' replaced with '****'

Example:
{
  "request_id": "...",
  "path": "/aggregate-tags/v2",
  "input": {"tags": ["a","b"], "token": "****"},
  "output": {"tags_csv": "a,b", "unique_count": 2}
}
