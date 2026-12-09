"""Captive portal DNS: redirect student devices, never the teacher laptop itself."""

from dnslib import A, QTYPE, RCODE, RR, DNSRecord

from app.services.dns_server import CaptivePortalDNS

LAPTOP = {
    "127.0.0.1": "255.0.0.0",
    "192.168.1.44": "255.255.255.0",  # home WiFi
    "192.168.137.1": "255.255.255.0",  # Windows Mobile Hotspot
}


def _server(monkeypatch, forwarded: bytes | None):
    dns = CaptivePortalDNS(redirect_ip="192.168.1.44", port=0)
    monkeypatch.setattr(dns, "_local_interfaces", lambda: LAPTOP)
    monkeypatch.setattr(dns, "_forward", lambda data, tcp: forwarded)
    return dns


def _query(name="opti-learn.com") -> bytes:
    return DNSRecord.question(name).pack()


def test_student_on_hotspot_gets_hotspot_address(monkeypatch):
    dns = _server(monkeypatch, forwarded=None)
    reply = DNSRecord.parse(dns._answer(_query(), "192.168.137.23", tcp=False))
    assert [str(rr.rdata) for rr in reply.rr] == ["192.168.137.1"]
    assert dns.last_clients == ["192.168.137.23"]


def test_laptop_lookup_is_forwarded_not_redirected(monkeypatch):
    # What the real DNS server would say about opti-learn.com.
    real = DNSRecord.question("opti-learn.com").reply()
    real.add_answer(RR("opti-learn.com", QTYPE.A, rdata=A("104.21.46.113"), ttl=300))
    dns = _server(monkeypatch, forwarded=real.pack())
    for own_ip in ("192.168.137.1", "127.0.0.1", "192.168.1.44"):
        reply = DNSRecord.parse(dns._answer(_query(), own_ip, tcp=False))
        assert [str(rr.rdata) for rr in reply.rr] == ["104.21.46.113"]
    assert dns.last_clients == []
    assert dns.forwarded_count == 3


def test_laptop_lookup_fails_cleanly_without_upstream(monkeypatch):
    dns = _server(monkeypatch, forwarded=None)
    reply = DNSRecord.parse(dns._answer(_query(), "192.168.137.1", tcp=False))
    assert reply.header.rcode == RCODE.SERVFAIL
    assert not reply.rr
    assert reply.q.qtype == QTYPE.A
