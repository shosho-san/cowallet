"""Apply the release policy to a full Trivy JSON image report."""
import json
import sys
from pathlib import Path


def main(path):
    report = json.loads(Path(path).read_text())
    results = report["Results"]
    if not any(r.get("Type") == "debian" and r.get("Class") == "os-pkgs"
               and r.get("Packages") for r in results):
        sys.exit("Missing Debian package inventory in the Trivy image report")

    critical = fixable_high = 0
    for result in results:
        for finding in result.get("Vulnerabilities", []):
            severity = finding["Severity"]
            fixed = (finding.get("FixedVersion") or "").strip()
            if severity == "CRITICAL" or (severity == "HIGH" and fixed):
                print(f"{severity} {finding['VulnerabilityID']} {finding['PkgName']} "
                      f"{finding['InstalledVersion']} (fixed: {fixed or 'unavailable'})")
                critical += severity == "CRITICAL"
                fixable_high += severity == "HIGH"
        for secret in result.get("Secrets", []):
            if secret["Severity"] == "CRITICAL":
                print(f"CRITICAL secret finding: {secret['RuleID']}")
                critical += 1

    print(f"Release policy: {critical} CRITICAL and {fixable_high} fixable HIGH findings.")
    return bool(critical or fixable_high)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
