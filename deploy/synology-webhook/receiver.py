"""Receive GitHub workflow notifications. Only the local checker can access Docker."""
import hashlib
import hmac
import json
from pathlib import Path

from starlette.applications import Starlette
from starlette.responses import Response
from starlette.routing import Route

REPOSITORY = "shosho-san/cowallet"
WORKFLOW = ".github/workflows/security-checks.yml"
MAX_BODY = 1024 * 1024


def published_latest(payload):
    if not isinstance(payload, dict):
        return False
    repo = payload.get("repository")
    run = payload.get("workflow_run")
    return (
        isinstance(repo, dict)
        and repo.get("full_name") == REPOSITORY
        and payload.get("action") == "completed"
        and isinstance(run, dict)
        and run.get("path") == WORKFLOW
        and run.get("status") == "completed"
        and run.get("conclusion") == "success"
        and run.get("head_branch") == "main"
        and run.get("event") in ("push", "workflow_dispatch")
    )


def create_app(secret_file="/run/secrets/github_hook", queue_dir="/queue"):
    secret = Path(secret_file).read_bytes().strip()
    if len(secret) < 32:
        raise ValueError("Configure a webhook secret of at least 32 bytes")
    pending = Path(queue_dir) / "pending"

    async def receive(request):
        signature = request.headers.get("x-hub-signature-256", "")
        if len(signature) != 71 or not signature.isascii():
            return Response(status_code=403)
        body = bytearray()
        async for part in request.stream():
            if len(body) + len(part) > MAX_BODY:
                return Response(status_code=413)
            body.extend(part)
        expected = "sha256=" + hmac.new(secret, body, hashlib.sha256).hexdigest()
        if not hmac.compare_digest(signature, expected):
            return Response(status_code=403)
        if request.headers.get("x-github-event") != "workflow_run":
            return Response(status_code=204)
        try:
            payload = json.loads(body)
        except (ValueError, RecursionError):
            return Response(status_code=400)
        if not published_latest(payload):
            return Response(status_code=204)
        # One durable wake-up suffices: the worker always checks the current tag.
        try:
            pending.mkdir(mode=0o700)
        except FileExistsError:
            pass
        return Response(status_code=202)

    return Starlette(routes=[Route("/github", receive, methods=["POST"])])
