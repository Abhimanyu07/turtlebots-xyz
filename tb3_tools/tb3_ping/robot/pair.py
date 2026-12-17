"""Fetch robot credentials after pinning the dashboard certificate from a pairing code."""

import argparse
import getpass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import ssl
from urllib.error import HTTPError
from urllib.request import build_opener, HTTPRedirectHandler, HTTPSHandler, ProxyHandler, Request


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Dashboard redirected the pairing request; check --server")


def pair(name, namespace, destination, code, server="tb3.local"):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", server):
        raise ValueError("Invalid dashboard hostname")
    if not re.fullmatch(r"[0-9a-f]{64}\.[A-Za-z0-9_-]{43}", code):
        raise ValueError("Copy the complete pairing code from Fleet controls → Add a robot")
    fingerprint, token = code.split(".")
    public = build_opener(ProxyHandler({}), NoRedirect())
    with public.open(f"http://{server}:8000/fleet-certificate", timeout=10) as response:
        certificate = response.read(16385)
    if len(certificate) > 16384 or not hmac.compare_digest(
            hashlib.sha256(certificate).hexdigest(), fingerprint):
        raise ValueError("Dashboard certificate does not match the pairing code")
    secure = build_opener(ProxyHandler({}), NoRedirect(), HTTPSHandler(
        context=ssl.create_default_context(cadata=certificate.decode("ascii"))))
    request = Request(f"https://{server}:8443/pair", method="POST",
                      data=json.dumps(dict(name=name, namespace=namespace, code=token)).encode(),
                      headers={"Content-Type": "application/json"})
    try:
        with secure.open(request, timeout=15) as response:
            payload = response.read(32769)
    except HTTPError as exc:
        raise ValueError(f"Pairing refused: {exc.read(2048).decode(errors='replace')}") from exc
    if len(payload) > 32768:
        raise ValueError("Oversized pairing response")
    files = json.loads(payload)
    cfg = json.loads(files["robot.json"])
    if cfg["name"] != name or cfg["namespace"] != namespace or files["tls.crt"].encode() != certificate:
        raise ValueError("Dashboard returned mismatched pairing settings")
    destination.mkdir(mode=0o700, parents=True, exist_ok=True)
    # Commit robot.json last so an interrupted download is retried next install.
    for filename in ("tls.crt", "release.pub", "robot.json"):
        path = destination / filename
        temporary = path.with_suffix(path.suffix + ".tmp")
        with open(temporary, "w", opener=lambda p, flags: os.open(p, flags, 0o600)) as stream:
            stream.write(files[filename])
        temporary.replace(path)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("name")
    parser.add_argument("namespace")
    parser.add_argument("destination", type=Path)
    parser.add_argument("--server", default="tb3.local")
    args = parser.parse_args()
    try:
        code = getpass.getpass("Pairing code from Fleet controls → Add a robot: ").strip()
        pair(args.name, args.namespace, args.destination, code, args.server)
    except (OSError, ValueError, KeyError) as exc:
        parser.exit(1, f"Pairing failed: {exc}\n")
