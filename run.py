#!/usr/bin/env python3
"""QR attendance server entrypoint.

Usage:
    python run.py

Requires ./certs/server.crt and ./certs/server.key (see README.md for how to
generate them). The app itself lives in the ``app`` package.
"""

from __future__ import annotations

import atexit
import os
import signal
import sys
from contextlib import suppress

from datetime import datetime, timedelta, timezone

from app import create_app, database
from app.config import Config
from app.network import cert_names, lan_ipv4_addresses, print_url_qr


def _write_pidfile() -> None:
    with suppress(OSError):
        Config.PID_FILE.write_text(str(os.getpid()), encoding="ascii")


def _remove_pidfile() -> None:
    with suppress(OSError):
        Config.PID_FILE.unlink(missing_ok=True)


def _handle_termination(signum: int, _frame: object) -> None:
    _remove_pidfile()
    sys.exit(0)


def _require_certs() -> None:
    if Config.SERVER_CERT.exists() and Config.SERVER_KEY.exists():
        return

    print("=== TLS CERTIFICATES NOT FOUND ===", file=sys.stderr)
    print(f"Place server.crt and server.key in: {Config.CERT_DIR}", file=sys.stderr)
    print("Create them with:  sh scripts/make_certs.sh   (see README.md, "
          "'Generate TLS certificates').", file=sys.stderr)
    sys.exit(1)


def _print_connection_info() -> None:
    """Print the URL phones should open, a QR code of it, and cert warnings."""
    addresses = lan_ipv4_addresses()
    cert_ips, cert_dns, expires = cert_names(Config.SERVER_CERT)

    if not addresses:
        print("No LAN address found - is this machine on the hotspot yet?")
    for addr in addresses:
        note = ""
        if cert_ips and addr not in cert_ips:
            note = "   <-- NOT in the certificate: phones will get a certificate error"
        print(f"Scanner page      : https://{addr}:{Config.PORT}/{note}")

    if cert_ips and addresses and addresses[0] not in cert_ips:
        extra = "" if addresses[0].startswith("172.20.10.") else f" {addresses[0]}"
        print(f"Re-issue the certificate with:  sh scripts/make_certs.sh{extra} "
              "(phones keep trusting the same CA)")

    if expires is not None:
        left = expires - datetime.now(timezone.utc)
        if left < timedelta(0):
            print("WARNING: certs/server.crt has EXPIRED - run sh scripts/make_certs.sh")
        elif left < timedelta(days=30):
            print(f"WARNING: certs/server.crt expires in {left.days} days - "
                  "run sh scripts/make_certs.sh")

    local_names = sorted(n for n in cert_dns if n.endswith(".local"))
    for name in local_names:
        print(f"Apple devices     : https://{name}:{Config.PORT}/  (survives IP changes)")

    if addresses:
        url = f"https://{addresses[0]}:{Config.PORT}/"
        print(f"\nScan this with each phone's camera to open {url}")
        print_url_qr(url)


def main() -> None:
    _require_certs()

    app = create_app()
    database.init_db()

    # Write PID so external start/stop scripts can manage this process.
    atexit.register(_remove_pidfile)
    signal.signal(signal.SIGTERM, _handle_termination)
    signal.signal(signal.SIGINT, _handle_termination)
    _write_pidfile()

    print(f"Scanning database : {Config.DATABASE_PATH}")
    print(f"CSV archive dir   : {Config.CSV_DIR}")
    print(f"Admin dashboard   : https://localhost:{Config.PORT}/admin")
    if app.config["ADMIN_PASSWORD"]:
        print("Admin auth       : enabled (ADMIN_PASSWORD is set)")
    else:
        print("Admin auth       : DISABLED (set ADMIN_PASSWORD to protect the dashboard)")
    _print_connection_info()

    app.run(
        host=Config.HOST,
        port=Config.PORT,
        ssl_context=(str(Config.SERVER_CERT), str(Config.SERVER_KEY)),
        threaded=True,  # required so the live SSE feed can stream alongside requests
    )


if __name__ == "__main__":
    main()
