"""Startup helpers: find this machine's LAN address and sanity-check the cert.

Used by run.py to print the URL scanning phones should open (plus a QR code
of it), and to warn before class if the server certificate doesn't cover the
address the laptop has right now - the most common classroom failure.
"""

from __future__ import annotations

import ipaddress
import socket
import ssl
from datetime import datetime, timezone
from pathlib import Path

# iPhone Personal Hotspot gateway; any routable address works for the trick below.
_PROBE_TARGETS = ("172.20.10.1", "192.168.2.1", "10.255.255.255")


def lan_ipv4_addresses() -> list[str]:
    """Best-guess LAN IPv4 addresses of this machine, most likely first.

    Uses the UDP-connect trick (no packets are sent) to find the address of
    the interface that routes to each probe target, then adds whatever the
    host name resolves to. Loopback and link-local addresses are dropped.
    """
    found: list[str] = []

    def add(addr: str) -> None:
        try:
            ip = ipaddress.ip_address(addr)
        except ValueError:
            return
        if ip.version == 4 and not ip.is_loopback and not ip.is_link_local and addr not in found:
            found.append(addr)

    for target in _PROBE_TARGETS:
        try:
            with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
                s.connect((target, 9))
                add(s.getsockname()[0])
        except OSError:
            continue

    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            add(str(info[4][0]))
    except OSError:
        pass

    # Hotspot addresses first: that is the classroom network.
    found.sort(key=lambda a: not a.startswith("172.20.10."))
    return found


def cert_names(cert_path: Path) -> tuple[set[str], set[str], datetime | None]:
    """(IP SANs, DNS SANs, expiry) of a PEM certificate.

    Relies on CPython's internal decoder; returns empty sets if unavailable so
    the caller simply skips the check.
    """
    try:
        info = ssl._ssl._test_decode_cert(str(cert_path))  # type: ignore[attr-defined]
    except Exception:
        return set(), set(), None
    ips = {value for kind, value in info.get("subjectAltName", ()) if kind == "IP Address"}
    dns = {value.lower() for kind, value in info.get("subjectAltName", ()) if kind == "DNS"}
    expires = None
    not_after = info.get("notAfter")
    if not_after:
        try:
            expires = datetime.fromtimestamp(ssl.cert_time_to_seconds(not_after), tz=timezone.utc)
        except ValueError:
            expires = None
    return ips, dns, expires


def print_url_qr(url: str) -> None:
    """Print a scannable QR code of ``url`` in the terminal, if qrcode is installed."""
    try:
        import qrcode  # type: ignore[import-untyped]
    except ImportError:
        print("(install the 'qrcode' package to get a scannable QR code of this URL here)")
        return
    qr = qrcode.QRCode(border=1)
    qr.add_data(url)
    qr.make(fit=True)
    qr.print_ascii(invert=True)
