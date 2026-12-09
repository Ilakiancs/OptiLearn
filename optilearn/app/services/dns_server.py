"""
Small UDP DNS responder for classroom captive-portal discovery.

When port 53 can bind, every DNS lookup from a student device resolves to the
teacher laptop. If it cannot bind, the QR/manual URL flow still works.

Lookups made by the teacher laptop itself are never redirected. While the Windows
Mobile Hotspot is on, Windows also sends the laptop's own lookups to the hotspot
adapter's DNS server, which is this one. Those are forwarded to the laptop's real
DNS servers instead, so the teacher's browser keeps working normally.
"""
from __future__ import annotations

import ipaddress
import socket
import sys
import threading
import time

import psutil
from dnslib import A, DNSRecord, QTYPE, RCODE, RR
from loguru import logger

_LOCAL_CACHE_SECONDS = 5.0
_UPSTREAM_CACHE_SECONDS = 30.0
_UPSTREAM_TIMEOUT_SECONDS = 2.0


def _local_ipv4_interfaces() -> dict[str, str]:
    """Map each IPv4 address on this machine to its netmask."""
    found: dict[str, str] = {}
    try:
        for addrs in psutil.net_if_addrs().values():
            for addr in addrs:
                if addr.family == socket.AF_INET and addr.address:
                    found[addr.address] = addr.netmask or "255.255.255.0"
    except Exception as exc:
        logger.debug("Could not list local addresses: {}", exc)
    return found


def _is_own_address(ip: str, local_ips: dict[str, str]) -> bool:
    try:
        if ipaddress.ip_address(ip).is_loopback:
            return True
    except ValueError:
        return False
    return ip in local_ips


def _usable_upstream(server: str, local_ips: dict[str, str]) -> bool:
    try:
        parsed = ipaddress.ip_address(server)
    except ValueError:
        return False
    if parsed.version != 4 or parsed.is_link_local or parsed.is_unspecified:
        return False
    # 127.0.0.1 and our own addresses would send the query straight back to us.
    return server != "127.0.0.1" and server not in local_ips


def _windows_dns_servers(local_ips: dict[str, str]) -> list[str]:
    """DNS servers of the adapters that currently have an address (from the registry)."""
    import winreg  # noqa: PLC0415

    servers: list[str] = []
    base = r"SYSTEM\CurrentControlSet\Services\Tcpip\Parameters\Interfaces"
    try:
        root = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, base)
    except OSError:
        return servers
    with root:
        index = 0
        while True:
            try:
                name = winreg.EnumKey(root, index)
            except OSError:
                break
            index += 1
            try:
                with winreg.OpenKey(root, name) as key:
                    values: dict[str, object] = {}
                    for value_name in ("IPAddress", "DhcpIPAddress", "NameServer", "DhcpNameServer"):
                        try:
                            values[value_name], _ = winreg.QueryValueEx(key, value_name)
                        except OSError:
                            pass
            except OSError:
                continue
            # Skip adapters that are disconnected: their saved DNS servers are stale.
            addresses = values.get("IPAddress") or []
            if isinstance(addresses, str):
                addresses = [addresses]
            addresses = [*addresses, str(values.get("DhcpIPAddress") or "")]
            if not any(address in local_ips for address in addresses):
                continue
            for value_name in ("NameServer", "DhcpNameServer"):
                for server in str(values.get(value_name) or "").replace(",", " ").split():
                    if server not in servers and _usable_upstream(server, local_ips):
                        servers.append(server)
    return servers


def _resolv_conf_dns_servers(local_ips: dict[str, str]) -> list[str]:
    servers: list[str] = []
    try:
        with open("/etc/resolv.conf", encoding="utf-8") as handle:
            for line in handle:
                parts = line.split()
                if len(parts) >= 2 and parts[0] == "nameserver":
                    if parts[1] not in servers and _usable_upstream(parts[1], local_ips):
                        servers.append(parts[1])
    except OSError:
        pass
    return servers


def _recv_exact(conn: socket.socket, length: int) -> bytes:
    data = b""
    while len(data) < length:
        chunk = conn.recv(length - len(data))
        if not chunk:
            break
        data += chunk
    return data


class CaptivePortalDNS:
    def __init__(self, redirect_ip: str, port: int = 53):
        self.redirect_ip = redirect_ip
        self.port = port
        self._thread: threading.Thread | None = None
        self._running = False
        self._sock: socket.socket | None = None
        self._tcp_sock: socket.socket | None = None
        self._started = threading.Event()
        self.active = False
        self.query_count = 0
        self.last_query_at: float | None = None
        self.last_clients: list[str] = []
        self.forwarded_count = 0
        self._local: dict[str, str] = {}
        self._local_at = 0.0
        self._upstreams: list[str] = []
        self._upstreams_at = 0.0

    def _local_interfaces(self) -> dict[str, str]:
        now = time.monotonic()
        if now - self._local_at > _LOCAL_CACHE_SECONDS:
            self._local = _local_ipv4_interfaces()
            self._local_at = now
        return self._local

    def _upstream_servers(self) -> list[str]:
        now = time.monotonic()
        if now - self._upstreams_at > _UPSTREAM_CACHE_SECONDS:
            local = self._local_interfaces()
            if sys.platform == "win32":
                self._upstreams = _windows_dns_servers(local)
            else:
                self._upstreams = _resolv_conf_dns_servers(local)
            self._upstreams_at = now
        return self._upstreams

    def _redirect_ip_for(self, client_ip: str) -> str:
        """The laptop address on the same network as the student device."""
        try:
            client = ipaddress.ip_address(client_ip)
        except ValueError:
            return self.redirect_ip
        for ip, netmask in self._local_interfaces().items():
            try:
                network = ipaddress.ip_network(f"{ip}/{netmask}", strict=False)
            except ValueError:
                continue
            if not network.is_loopback and client in network:
                return ip
        return self.redirect_ip

    def _forward(self, data: bytes, tcp: bool) -> bytes | None:
        for server in self._upstream_servers():
            try:
                if tcp:
                    with socket.create_connection((server, 53), timeout=_UPSTREAM_TIMEOUT_SECONDS) as conn:
                        conn.sendall(len(data).to_bytes(2, "big") + data)
                        length = int.from_bytes(_recv_exact(conn, 2), "big")
                        reply = _recv_exact(conn, length)
                else:
                    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as conn:
                        conn.settimeout(_UPSTREAM_TIMEOUT_SECONDS)
                        conn.sendto(data, (server, 53))
                        reply, _ = conn.recvfrom(65535)
                if reply:
                    return reply
            except OSError:
                continue
        return None

    def _answer(self, data: bytes, client_ip: str, tcp: bool) -> bytes:
        if _is_own_address(client_ip, self._local_interfaces()):
            forwarded = self._forward(data, tcp)
            if forwarded is not None:
                self.forwarded_count += 1
                return forwarded
            # No upstream reachable: fail this server so Windows tries the next one,
            # rather than sending the teacher's browser to the laptop for every site.
            reply = DNSRecord.parse(data).reply()
            reply.header.rcode = RCODE.SERVFAIL
            return reply.pack()

        request = DNSRecord.parse(data)
        reply = request.reply()
        qname = str(request.q.qname)
        reply.add_answer(RR(qname, QTYPE.A, rdata=A(self._redirect_ip_for(client_ip)), ttl=10))
        self._record_query(client_ip)
        return reply.pack()

    def _handle(self, data: bytes, addr: tuple[str, int], sock: socket.socket) -> None:
        try:
            sock.sendto(self._answer(data, addr[0], tcp=False), addr)
        except Exception as exc:
            logger.debug("DNS handler error: {}", exc)

    def _record_query(self, ip: str) -> None:
        self.query_count += 1
        self.last_query_at = time.time()
        if ip not in self.last_clients:
            self.last_clients.append(ip)
            self.last_clients = self.last_clients[-20:]

    def _handle_tcp_client(self, conn: socket.socket, addr: tuple[str, int]) -> None:
        try:
            with conn:
                conn.settimeout(5.0)
                length_bytes = _recv_exact(conn, 2)
                if len(length_bytes) != 2:
                    return
                length = int.from_bytes(length_bytes, "big")
                data = _recv_exact(conn, length)
                payload = self._answer(data, addr[0], tcp=True)
                conn.sendall(len(payload).to_bytes(2, "big") + payload)
        except Exception as exc:
            logger.debug("DNS TCP handler error: {}", exc)

    def _serve_tcp(self) -> None:
        try:
            self._tcp_sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._tcp_sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._tcp_sock.settimeout(1.0)
            self._tcp_sock.bind(("0.0.0.0", self.port))
            self._tcp_sock.listen(16)
            while self._running:
                try:
                    conn, addr = self._tcp_sock.accept()
                    threading.Thread(
                        target=self._handle_tcp_client,
                        args=(conn, addr),
                        daemon=True,
                    ).start()
                except socket.timeout:
                    continue
                except OSError:
                    break
        except Exception as exc:
            logger.debug("DNS TCP listener unavailable: {}", exc)
        finally:
            if self._tcp_sock:
                try:
                    self._tcp_sock.close()
                except OSError:
                    pass
                self._tcp_sock = None

    def _serve(self) -> None:
        try:
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.settimeout(1.0)
            self._sock.bind(("0.0.0.0", self.port))
            self.active = True
            self._started.set()
            threading.Thread(target=self._serve_tcp, daemon=True).start()
            logger.info(
                "Captive portal DNS active; all domains redirect to {}",
                self.redirect_ip,
            )
            while self._running:
                try:
                    data, addr = self._sock.recvfrom(512)
                    threading.Thread(
                        target=self._handle,
                        args=(data, addr, self._sock),
                        daemon=True,
                    ).start()
                except socket.timeout:
                    continue
                except OSError:
                    break
        except PermissionError:
            self.active = False
            self._started.set()
            logger.warning(
                "DNS port 53 requires administrator privileges. "
                "Captive portal auto-connect disabled. "
                "Students can still connect via QR code or manual URL."
            )
        except Exception as exc:
            self.active = False
            self._started.set()
            logger.error("DNS server could not start: {}", exc)
        finally:
            self.active = False
            if self._sock:
                try:
                    self._sock.close()
                except OSError:
                    pass
                self._sock = None

    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return self.active
        self._running = True
        self._started.clear()
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        self._started.wait(timeout=0.75)
        return self.active

    def stop(self) -> None:
        self._running = False
        if self._sock:
            try:
                self._sock.close()
            except OSError:
                pass
        if self._tcp_sock:
            try:
                self._tcp_sock.close()
            except OSError:
                pass


_dns: CaptivePortalDNS | None = None


def start_captive_portal(redirect_ip: str) -> bool:
    global _dns
    if _dns and _dns.active and _dns.redirect_ip == redirect_ip:
        return True
    if _dns:
        _dns.stop()
    _dns = CaptivePortalDNS(redirect_ip=redirect_ip)
    return _dns.start()


def stop_captive_portal() -> None:
    if _dns:
        _dns.stop()


def is_captive_portal_active() -> bool:
    return bool(_dns and _dns.active)


def captive_portal_stats() -> dict:
    return {
        "active": bool(_dns and _dns.active),
        "query_count": _dns.query_count if _dns else 0,
        "last_query_at": _dns.last_query_at if _dns else None,
        "last_clients": list(_dns.last_clients) if _dns else [],
        "forwarded_for_this_laptop": _dns.forwarded_count if _dns else 0,
    }
