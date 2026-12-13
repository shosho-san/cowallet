#!/usr/bin/env bash
set -euo pipefail

suite=$1
role=$2
work="$RUNNER_TEMP/image-$suite"
reports="$RUNNER_TEMP/reports/$suite"
mkdir -p "$work/layout" "$reports"
docker buildx build --pull --platform linux/amd64 --provenance=false \
  --build-arg "PYTHON_BASE=3.12-slim-$suite" --output "type=oci,dest=$work/image.tar" .
tar -xf "$work/image.tar" -C "$work/layout"
digest=$(skopeo inspect --raw "oci-archive:$work/image.tar" | sha256sum | cut -d' ' -f1)
echo "sha256:$digest" > "$reports/digest.txt"

trivy=(docker run --rm -v "$RUNNER_TEMP/trivy-cache:/cache" -v "$reports:/reports"
       -v "$work/layout:/image:ro" "$TRIVY_IMAGE")
"${trivy[@]}" image --cache-dir /cache --skip-db-update --input /image \
  --list-all-pkgs --format json --output /reports/trivy.json
"${trivy[@]}" convert --format cyclonedx --output /reports/sbom.cdx.json /reports/trivy.json
# A comparison image is never promoted. Both reports include all severities.
counts=$(jq -er '[.Results[]? | (.Vulnerabilities[]?, .Secrets[]?) | .Severity] |
                  [(map(select(. == "HIGH")) | length), (map(select(. == "CRITICAL")) | length)] | @tsv' "$reports/trivy.json")
read -r high critical <<< "$counts"
printf 'high=%s\ncritical=%s\n' "$high" "$critical" >> "$GITHUB_OUTPUT"
echo "$suite ($role), sha256:$digest — $high HIGH, $critical CRITICAL" >> "$GITHUB_STEP_SUMMARY"

skopeo copy "oci-archive:$work/image.tar" "docker-daemon:cowallet-smoke:$suite"
name="cowallet-smoke-$suite"
trap 'docker rm -f "$name" >/dev/null 2>&1 || true' EXIT
docker run -d --name "$name" --security-opt no-new-privileges "cowallet-smoke:$suite"
if ! timeout 60s bash -c 'until docker exec "$1" python -c "from urllib.request import urlopen; urlopen(\"http://127.0.0.1:8000/health\", timeout=1)" >/dev/null 2>&1; do sleep 1; done' _ "$name"; then
    docker logs "$name"
    exit 1
fi
docker exec --user 1000:1000 "$name" python -c '
from pathlib import Path
import shutil
import sqlite3
from urllib.request import urlopen
from webauthn import generate_registration_options
for path in ("/home", "/operations", "/together", "/settings/me"):
    with urlopen(f"http://127.0.0.1:8000{path}", timeout=5) as response:
        assert response.headers.get_content_type() == "text/html", path
for tool in ("mount", "nsenter", "infocmp"):
    assert shutil.which(tool) is None, f"Unexpected runtime executable: {tool}"
    for directory in ("/bin", "/usr/bin"):
        assert not (Path(directory) / tool).exists(), (directory, tool)
for root in (Path("/usr"), Path("/opt")):
    for component in ("systemd-homed", "Archive/Tar.pm"):
        assert not any(root.rglob(component)), f"Unexpected runtime component: {component}"
status = Path("/proc/1/status").read_text().splitlines()
for field in ("Uid:", "Gid:"):
    assert next(line for line in status if line.startswith(field)).split()[1:] == ["1000"] * 4
with sqlite3.connect("file:/data/cowallet.db?mode=rw", uri=True) as db:
    db.execute("BEGIN IMMEDIATE")
    assert db.execute("SELECT COUNT(*) FROM registration_slots WHERE consumed=0").fetchone() == (2,)
    db.rollback()
assert generate_registration_options(rp_id="example.org", rp_name="CI", user_name="CI").challenge
'
if [[ "$role" == release ]]; then
    cp "$reports/digest.txt" "$work/digest.txt"
fi
