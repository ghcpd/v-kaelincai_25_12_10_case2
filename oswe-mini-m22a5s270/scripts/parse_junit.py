import sys
import xml.etree.ElementTree as ET
import json


def parse_junit(xml_path, out_json):
    tree = ET.parse(xml_path)
    root = tree.getroot()
    # Handle both <testsuite> and <testsuites> roots
    if root.tag == "testsuites":
        suite = root.find("testsuite")
    else:
        suite = root
    total = int(suite.attrib.get("tests", 0))
    failures = int(suite.attrib.get("failures", 0))
    errors = int(suite.attrib.get("errors", 0))
    skipped = int(suite.attrib.get("skipped", 0))
    passed = total - failures - errors - skipped
    summary = {
        "total": total,
        "passed": passed,
        "failures": failures,
        "errors": errors,
        "skipped": skipped
    }
    with open(out_json, "w") as fh:
        json.dump(summary, fh, indent=2)


if __name__ == "__main__":
    parse_junit(sys.argv[1], sys.argv[2])
