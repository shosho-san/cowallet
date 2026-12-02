#!/bin/sh
set -eu

uid=$(id -u)
gid=$(id -g)
if [ "$uid" = 0 ]; then
    uid=${PUID:-1000}
    gid=${PGID:-1000}
else
    if [ "${PUID:-$uid}" != "$uid" ] || [ "${PGID:-$gid}" != "$gid" ]; then
        echo "Container user must match PUID and PGID." >&2
        exit 1
    fi
fi
for id in "$uid" "$gid"; do
    case "$id" in
        ''|0*|*[!0-9]*) echo "PUID and PGID must be positive numeric IDs." >&2; exit 1 ;;
    esac
done
if [ "$(id -u)" = 0 ]; then
    exec gosu "$uid:$gid" "$0" "$@"
fi
if [ ! -d /data ] || [ ! -w /data ] || [ ! -x /data ]; then
    echo "Grant UID $uid and GID $gid write and search access to /data." >&2
    exit 1
fi
for file in /data/cowallet.db /data/cowallet.db-shm /data/cowallet.db-wal /data/cowallet.db-journal; do
    if [ -e "$file" ] && { [ ! -r "$file" ] || [ ! -w "$file" ]; }; then
        echo "Grant UID $uid and GID $gid read/write access to $file." >&2
        exit 1
    fi
done
exec "$@"
