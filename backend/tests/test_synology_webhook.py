import hashlib
import hmac
import json
import os
from pathlib import Path
import select
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from starlette.testclient import TestClient

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "deploy/synology-webhook"))
import checker
import receiver
sys.path.pop(0)


def publication():
    return {"action": "completed", "repository": {"full_name": "shosho-san/cowallet"},
            "workflow_run": {"path": ".github/workflows/security-checks.yml", "status": "completed",
                             "conclusion": "success", "head_branch": "main", "event": "push"}}


class WebhookTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.directory = Path(temp.name)
        self.secret = os.urandom(32).hex().encode()
        key = self.directory / "secret"
        key.write_bytes(self.secret)
        self.queue = self.directory / "queue"
        self.queue.mkdir()
        self.client = TestClient(receiver.create_app(key, self.queue))
        self.addCleanup(self.client.close)

    def send(self, body, event="workflow_run", key=None):
        signature = hmac.new(key or self.secret, body, hashlib.sha256).hexdigest()
        return self.client.post("/github", content=body, headers={
            "X-Hub-Signature-256": "sha256=" + signature, "X-GitHub-Event": event})

    def test_signed_ping_and_invalid_requests_do_not_wake_checker(self):
        self.assertEqual(self.send(b"{}", "ping").status_code, 204)
        self.assertEqual(self.send(b"{}", key=b"wrong").status_code, 403)
        self.assertEqual(self.client.post("/github").status_code, 403)
        self.assertEqual(self.send(b"{").status_code, 400)
        self.assertEqual(self.send(b" " * (receiver.MAX_BODY + 1)).status_code, 413)
        self.assertEqual(list(self.queue.iterdir()), [])

    def test_ignore_unrelated_events(self):
        for field, value in [("event", "pull_request"), ("head_branch", "develop"),
                             ("conclusion", "failure"), ("path", ".github/workflows/other.yml"),
                             ("status", "in_progress")]:
            payload = publication()
            payload["workflow_run"][field] = value
            self.assertEqual(self.send(json.dumps(payload).encode()).status_code, 204)
        payload = publication()
        payload["repository"]["full_name"] = "elsewhere/cowallet"
        self.assertEqual(self.send(json.dumps(payload).encode()).status_code, 204)
        self.assertEqual(list(self.queue.iterdir()), [])

    def test_wakes_kernel_watcher_and_coalesces_deliveries_across_restarts(self):
        fd = checker.watch_directory(self.queue)
        self.addCleanup(os.close, fd)
        payload = publication()
        payload["workflow_run"]["event"] = "workflow_dispatch"
        body = json.dumps(payload).encode()
        for _ in range(2):
            self.assertEqual(self.send(body).status_code, 202)
        self.assertEqual(select.select([fd], [], [], 1)[0], [fd])
        self.assertTrue(checker.claim(self.queue))
        self.assertTrue(checker.claim(self.queue))  # restart with an unfinished check
        self.assertEqual(self.send(body).status_code, 202)  # publication during a check
        (self.queue / "checking").rmdir()
        self.assertTrue(checker.claim(self.queue))
        (self.queue / "checking").rmdir()
        self.assertFalse(checker.claim(self.queue))

    def test_checker_compares_running_image_and_retries_unsent_mail(self):
        with patch.object(subprocess, "check_output") as docker, patch.object(subprocess, "run") as mail:
            def check(active="old", latest="new", status="running"):
                docker.side_effect = [latest, latest, f"{status} {active}"]
                checker.check_image(self.directory, "test@example.org")

            check(active="new")
            mail.assert_not_called()
            self.assertEqual(docker.call_args_list[0].args[0], ["docker", "pull", "--quiet", checker.IMAGE])
            with self.assertRaises(RuntimeError):
                check(status="exited")
            mail.side_effect = subprocess.CalledProcessError(1, "ssmtp")
            with self.assertRaises(subprocess.CalledProcessError):
                check()
            self.assertFalse((self.directory / "last-notified").exists())
            mail.reset_mock(side_effect=True)
            check()
            check()
            self.assertEqual(mail.call_count, 1)
            check(latest="newer")
            self.assertEqual(mail.call_count, 2)


if __name__ == "__main__":
    unittest.main()
