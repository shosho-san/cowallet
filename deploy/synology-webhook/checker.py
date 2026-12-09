"""DSM boot task. Wake on a local marker and check only the configured Cowallet image."""
import argparse
import ctypes
import fcntl
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
from email.message import EmailMessage

IMAGE = "ghcr.io/shosho-san/cowallet:latest"
CONTAINER = "cowallet"


def check_image(state, recipient):
    def docker(*args):
        return subprocess.check_output(["docker", *args], text=True, timeout=600).strip()

    docker("pull", "--quiet", IMAGE)
    latest = docker("image", "inspect", "--format", "{{.Id}}", IMAGE)
    active = docker("container", "inspect", "--format", "{{.State.Status}} {{.Image}}", CONTAINER)
    status, image = active.split()
    if status != "running":
        raise RuntimeError("État du conteneur cowallet : " + status)
    memo = state / "last-notified"
    if image == latest:
        if memo.exists():
            memo.unlink()
        print("Cowallet est à jour.", flush=True)
        return
    if memo.exists() and memo.read_text() == latest:
        print("Image déjà signalée.", flush=True)
        return
    message = EmailMessage()
    message["To"] = recipient
    message["Subject"] = "Mise à jour Cowallet disponible"
    message.set_content("Le NAS a téléchargé la nouvelle image Cowallet.\n"
                        "L’application continue de tourner sur l’image précédente.\n"
                        f"Image active : {image}\nImage disponible : {latest}\n")
    subprocess.run(["ssmtp", recipient], input=message.as_bytes(), check=True, timeout=60)
    temp = state / "last-notified.tmp"
    temp.write_text(latest)
    temp.replace(memo)
    print("Mise à jour Cowallet signalée par e-mail.", flush=True)


def watch_directory(directory):
    # inotify is provided by the DSM Linux kernel. Register before examining markers.
    libc = ctypes.CDLL(None, use_errno=True)
    fd = libc.inotify_init1(os.O_CLOEXEC)
    if fd < 0:
        raise OSError(ctypes.get_errno(), "inotify_init1")
    if libc.inotify_add_watch(fd, os.fsencode(directory), 0x100 | 0x80) < 0:  # CREATE | MOVED_TO
        os.close(fd)
        raise OSError(ctypes.get_errno(), "inotify_add_watch")
    return fd


def claim(queue):
    active = queue / "checking"
    if active.exists():
        return True
    try:
        (queue / "pending").rename(active)
    except FileNotFoundError:
        return False
    return True


def run(queue, state, recipient):
    state.mkdir(mode=0o700, exist_ok=True)
    with (state / "lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        fd = watch_directory(queue)
        delay = 5
        try:
            while True:
                if not claim(queue):
                    os.read(fd, 4096)
                    continue
                try:
                    check_image(state, recipient)
                except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as error:
                    print(f"Contrôle à reprendre dans {delay} s : {error}", file=sys.stderr, flush=True)
                    time.sleep(delay)
                    delay = min(delay * 2, 300)
                    continue
                (queue / "checking").rmdir()
                delay = 5
        finally:
            os.close(fd)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--queue", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    parser.add_argument("--email", required=True)
    args = parser.parse_args()
    if args.email.startswith("-") or "@" not in args.email or any(c.isspace() for c in args.email):
        parser.error("Indiquer une adresse e-mail destinataire")
    os.environ["PATH"] = "/var/packages/ContainerManager/target/usr/bin:/usr/local/bin:/usr/syno/bin:/usr/sbin:/usr/bin:/sbin:/bin"
    for tool in ("docker", "ssmtp"):
        if not shutil.which(tool):
            parser.error(f"Commande DSM introuvable : {tool}")
    run(args.queue, args.state, args.email)
