"""SSRF guard for outbound webhooks (API.md §10.7, ARCHITECTURE §6). Stdlib only.

Rules: https only, port 443 or 8443, no credentials in the URL, at most 500 characters, no internal-looking host
names, and every resolved address must be globally routable (no private, loopback, link-local, CGNAT/shared, reserved,
multicast or unspecified ranges, including IPv4 addresses embedded in IPv4-mapped, NAT64 and 6to4 IPv6 addresses) and
outside the cloud platform endpoints in `_BLOCKED_NETWORKS` (Azure WireServer 168.63.129.16 is a *public* address).
`resolve_public_target` returns the vetted address so the sender can connect to exactly that IP (no second DNS lookup,
which would allow DNS rebinding); the URL is re-vetted (fresh DNS) before every delivery attempt (docs/SECURITY.md).
"""

from __future__ import annotations

import ipaddress
import socket
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.parse import urlsplit

Resolver = Callable[..., list[tuple[Any, ...]]]

_NAT64 = (ipaddress.ip_network("64:ff9b::/96"), ipaddress.ip_network("64:ff9b:1::/48"))
# Globally routable on paper, but platform/metadata endpoints that must never be reachable from a webhook.
_BLOCKED_NETWORKS = (
    ipaddress.ip_network("168.63.129.16/32"),  # Azure WireServer / platform DNS + health
    ipaddress.ip_network("169.254.0.0/16"),  # link-local incl. IMDS 169.254.169.254 (also non-global)
    ipaddress.ip_network("100.100.100.200/32"),  # Alibaba Cloud metadata
    ipaddress.ip_network("fd00:ec2::254/128"),  # AWS IMDS over IPv6
)
ALLOWED_PORTS = frozenset({443, 8443})
MAX_URL_LENGTH = 500
_BLOCKED_HOST_SUFFIXES = (".local", ".localhost", ".internal", ".intranet", ".lan", ".home.arpa", ".corp")
_BLOCKED_HOSTS = frozenset({"localhost", "metadata", "metadata.google.internal", "metadata.azure.com"})


def _embedded_ipv4(ip: ipaddress.IPv6Address) -> ipaddress.IPv4Address | None:
    if ip.ipv4_mapped is not None:
        return ip.ipv4_mapped
    if ip.sixtofour is not None:
        return ip.sixtofour
    if any(ip in net for net in _NAT64):
        return ipaddress.IPv4Address(int(ip) & 0xFFFFFFFF)
    return None


def is_public_address(address: str) -> bool:
    try:
        ip: ipaddress.IPv4Address | ipaddress.IPv6Address = ipaddress.ip_address(address.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        if ip.teredo is not None:
            return False
        embedded = _embedded_ipv4(ip)
        if embedded is not None:
            ip = embedded
    if any(ip.version == net.version and ip in net for net in _BLOCKED_NETWORKS):
        return False
    return ip.is_global and not ip.is_multicast


def _blocked_hostname(hostname: str) -> bool:
    host = hostname.rstrip(".").lower()
    return host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_HOST_SUFFIXES) or "." not in host and ":" not in host


@dataclass(frozen=True)
class Target:
    """A vetted destination: connect to `address`, but send Host/SNI `hostname` (TLS verifies the hostname)."""

    hostname: str
    port: int
    address: str


def resolve_public_target(url: str, resolver: Resolver = socket.getaddrinfo) -> Target | None:
    if len(url) > MAX_URL_LENGTH or any(ord(c) < 0x21 for c in url):
        return None
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname or parts.username or parts.password:
        return None
    if _blocked_hostname(parts.hostname):
        return None
    try:
        port = parts.port or 443
        if port not in ALLOWED_PORTS:
            return None
        infos = resolver(parts.hostname, port, proto=socket.IPPROTO_TCP)
    except (OSError, UnicodeError, ValueError):
        return None
    addresses = sorted({str(info[4][0]) for info in infos})
    if not addresses or not all(is_public_address(a) for a in addresses):
        return None
    return Target(parts.hostname, port, addresses[0])


def is_safe_webhook_url(url: str, resolver: Resolver = socket.getaddrinfo) -> bool:
    return resolve_public_target(url, resolver) is not None
