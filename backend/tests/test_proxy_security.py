import ipaddress
from starlette.requests import Request
from app import limiter

def test_forwarded_ip(monkeypatch):
    monkeypatch.setattr(limiter, "_TRUSTED", [ipaddress.ip_network("172.18.0.1/32")])
    def request(peer, forwarded):
        return Request({"type": "http", "client": (peer, 1234), "headers": [(b"x-forwarded-for", forwarded.encode())]})
    assert limiter.client_ip(request("172.18.0.1", "198.51.100.1, 203.0.113.2")) == "203.0.113.2"
    assert limiter.client_ip(request("203.0.113.2", "198.51.100.1")) == "203.0.113.2"
    assert limiter.client_ip(request("172.18.0.1", "invalid")) == "172.18.0.1"
