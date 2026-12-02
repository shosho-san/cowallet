#!/bin/bash
# Run as root on Cortex. Argument: verified GHCR manifest digest.
set -Eeuo pipefail
umask 077
cd /volume1/docker/cowallet
[[ $(id -u) == 0 && ${1:-} =~ ^sha256:[0-9a-f]{64}$ ]] || { echo "Run as root with the published sha256 digest." >&2; exit 1; }
image="ghcr.io/shosho-san/cowallet@$1"
old=$(docker inspect -f '{{.Image}}' cowallet)
project=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project"}}' cowallet)
service=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.service"}}' cowallet)
live_data=$(docker inspect -f '{{range .Mounts}}{{if eq .Destination "/data"}}{{.Source}}{{end}}{{end}}' cowallet)
[[ "$service" == cowallet && -n "$project" && "$live_data" == "$PWD/data" ]]
[[ "$(docker image inspect -f '{{.Os}}/{{.Architecture}}' "$old")" == linux/amd64 ]]
files=$(docker inspect -f '{{index .Config.Labels "com.docker.compose.project.config_files"}}' cowallet)
IFS=, read -ra configs <<< "$files"
compose=(docker compose -p "$project")
for f in "${configs[@]}"; do [[ -f "$f" ]]; compose+=(-f "$f"); done

lock=.cortex-deploy.lock
mkdir "$lock" || { echo "Another deployment or recovery lock exists: $PWD/$lock" >&2; exit 1; }
stage=
phase=preflight
backup="$PWD/backups/cortex-$(date -u +%Y%m%dT%H%M%SZ)-$$"
mkdir -p "$backup"
helper=(docker run --rm -i --network none --user 1032:100 --entrypoint python)
restore_db() {
    "${helper[@]}" --mount "type=bind,src=$live_data,dst=/data" "$old" -c '
import shutil, sqlite3, sys, tempfile
with tempfile.NamedTemporaryFile() as f:
    shutil.copyfileobj(sys.stdin.buffer, f); f.flush()
    src = sqlite3.connect(f.name)
    assert src.execute("PRAGMA quick_check").fetchall() == [("ok",)]
    dst = sqlite3.connect("file:/data/cowallet.db?mode=rw", uri=True)
    src.backup(dst); dst.close(); src.close()
' < "$backup/cowallet.db"
}
finish() {
    code=$?
    trap - EXIT INT TERM
    set +e
    if [[ "$phase" == stopped ]]; then
        docker start cowallet >/dev/null || echo "Restart the previous container manually." >&2
    elif [[ "$phase" == switching ]]; then
        echo "Deployment failed. Restoring the previous database and service." >&2
        if "${compose[@]}" stop "$service" && restore_db && cat "$backup/compose.original" > "$edited" &&
           "${compose[@]}" -f "$backup/rollback.yaml" up -d --no-deps --no-build "$service"; then
            echo "Previous image restarted. Backup: $backup" >&2
        else
            echo "Automatic rollback incomplete. Keep the backup: $backup" >&2
        fi
    fi
    [[ -z "$stage" ]] || rm -f "$stage"
    rm -f "$backup/current.json" "$backup/proposed.json"
    rmdir "$lock"
    exit "$code"
}
trap finish EXIT
trap 'exit 130' INT
trap 'exit 143' TERM
docker pull "$image"
if [[ "$(docker inspect -f '{{.Config.Image}}' cowallet)" == "$image" && "$(docker inspect -f '{{.State.Running}}' cowallet)" == true ]]; then
    echo "Cowallet already uses $image"
    exit 0
fi
# Retain a local reference even if the old registry tag changes.
previous="cowallet-cortex-rollback:$(basename "$backup")"
docker image tag "$old" "$previous"
printf 'services:\n  cowallet:\n    image: %s\n' "$previous" > "$backup/rollback.yaml"
"${compose[@]}" config --format json > "$backup/current.json"
# Locate the literal image declaration without touching any environment or secret.
edited=
for f in "${configs[@]}"; do
    if grep -Eq '^[[:space:]]*image:.*ghcr\.io/shosho-san/cowallet' "$f"; then edited=$f; fi
done
[[ -n "$edited" ]] || { echo "Could not locate Cowallet image in the active Compose files." >&2; exit 1; }
stage=$(mktemp "$(dirname "$edited")/.cortex-candidate.XXXXXX")
cp -p "$edited" "$backup/compose.original"
awk -v img="$image" '
    /^[[:space:]]*image:[[:space:]]*["\047]?ghcr\.io\/shosho-san\/cowallet([:@][^[:space:]"\047#]+)?["\047]?[[:space:]]*(#.*)?$/ {sub(/ghcr\.io\/shosho-san\/cowallet([:@][^[:space:]"\047#]+)?/,img); n++} {print} END{if(n!=1)exit 1}
' "$edited" > "$stage"
proposed=(docker compose -p "$project")
for f in "${configs[@]}"; do
    if [[ "$f" == "$edited" ]]; then proposed+=(-f "$stage"); else proposed+=(-f "$f"); fi
done
"${proposed[@]}" config --format json > "$backup/proposed.json"
# Only the image may change; credentials are kept off stdout.
docker run --rm --network none --user 0:0 --entrypoint python --mount "type=bind,src=$backup,dst=/check,readonly" "$old" -c '
import json,sys
old=json.load(open("/check/current.json")); new=json.load(open("/check/proposed.json"))
s=new["services"]["cowallet"]; assert s["image"]==sys.argv[1]
s["image"]=old["services"]["cowallet"]["image"]; assert old==new
' "$image"
# Stop the writer before backing up, and keep it stopped through migration.
phase=stopped
"${compose[@]}" stop "$service"
"${helper[@]}" --mount "type=bind,src=$live_data,dst=/data" "$old" -c '
import shutil, sqlite3, sys, tempfile
src=sqlite3.connect("file:/data/cowallet.db?mode=ro", uri=True)
with tempfile.NamedTemporaryFile() as f:
    dst=sqlite3.connect(f.name); src.backup(dst)
    assert dst.execute("PRAGMA quick_check").fetchall()==[("ok",)]
    dst.close(); f.seek(0); shutil.copyfileobj(f, sys.stdout.buffer)
src.close()
' > "$backup/cowallet.db"
[[ -s "$backup/cowallet.db" ]]
phase=switching
cat "$stage" > "$edited"
"${compose[@]}" up -d --no-deps --no-build "$service"
for ((i=0;i<45;i++)); do
    if docker exec --user 1032:100 cowallet python -c '
import json,sqlite3
from pathlib import Path
from urllib.request import urlopen
assert json.load(urlopen("http://127.0.0.1:8000/health",timeout=2))["status"]=="ok"
fields=dict(l.split(":",1) for l in Path("/proc/1/status").read_text().splitlines() if ":" in l)
assert fields["Uid"].split()==["1032"]*4 and fields["Gid"].split()==["100"]*4
with sqlite3.connect("file:/data/cowallet.db?mode=rw",uri=True) as db:
    db.execute("BEGIN IMMEDIATE")
    assert db.execute("SELECT COUNT(*) FROM registration_slots").fetchone()==(2,)
    db.rollback()
' >/dev/null 2>&1; then
        [[ "$(docker inspect -f '{{.Image}}' cowallet)" == "$(docker image inspect -f '{{.Id}}' "$image")" ]]
        phase=done
        echo "OK Cortex: $image, application healthy, UID/GID 1032:100, SQLite writable. Backup: $backup"
        exit 0
    fi
    sleep 2
done
echo "Cowallet failed the readiness or identity check." >&2
exit 1
