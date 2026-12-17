"""Provision robots, publish signed ROS source releases, and serve the fleet dashboard."""

import argparse
import base64
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import hmac
import json
from ipaddress import IPv4Address
import os
from pathlib import Path
import re
import secrets
import shutil
import sqlite3
import subprocess
import tarfile
import tempfile
from threading import Lock
import time
from uuid import uuid4

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse
from fastapi.security import HTTPBasic, HTTPBasicCredentials
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from typing import Literal

BASE = Path(__file__).resolve().parent
DATA = Path(os.environ.get("TB3_FLEET_DATA", BASE / "data/fleet")).resolve()
NAME = re.compile(r"[a-z0-9][a-z0-9_-]{0,39}")
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")
ONLINE = 15
COMMAND_TTL = 20
BASELINE = "local"
app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=BASE / "static"), name="static")
templates = Jinja2Templates(directory=BASE / "templates")
basic = HTTPBasic()
# Ephemeral, per-robot input. The fleet server runs with one worker.
drive_lock = Lock()
drive_sessions = {}
drive_receivers = {}
DRIVE_TTL = 0.6
pairing_lock = Lock()
PAIRING_TTL = 15 * 60



@contextmanager
def database():
    conn = sqlite3.connect(DATA / "fleet.sqlite", timeout=10)
    conn.row_factory = sqlite3.Row
    try:
        with conn:
            yield conn
    finally:
        conn.close()


def digest(value):
    return hashlib.sha256(value.encode()).hexdigest()


def init(host):
    if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.-]{0,252}", host):
        raise ValueError("Provide the laptop DNS hostname used by robots and browsers")
    try:
        identity = f"IP:{IPv4Address(host)}"
    except ValueError:
        identity = f"DNS:{host}"
    DATA.parent.mkdir(parents=True, exist_ok=True)
    DATA.mkdir(mode=0o700)  # Refuse to overwrite a fleet or rotate trust silently.
    (DATA / "releases").mkdir()
    (DATA / "pairings").mkdir()
    subprocess.run(["openssl", "req", "-x509", "-newkey", "rsa:3072", "-nodes", "-days",
                    "730", "-subj", f"/CN={host}", "-addext",
                    f"subjectAltName={identity},DNS:localhost,IP:127.0.0.1",
                    "-keyout", DATA / "tls.key", "-out", DATA / "tls.crt"], check=True)
    subprocess.run(["openssl", "genpkey", "-algorithm", "ED25519", "-out",
                    DATA / "release.key"], check=True)
    subprocess.run(["openssl", "pkey", "-in", DATA / "release.key", "-pubout",
                    "-out", DATA / "release.pub"], check=True)
    (DATA / "host").write_text(host)
    (DATA / "operator.password").write_text(secrets.token_urlsafe(32))
    with database() as db:
        db.execute("""CREATE TABLE robots (
            name TEXT PRIMARY KEY, credential TEXT NOT NULL, assigned TEXT DEFAULT 'local',
            report TEXT DEFAULT '{}', seen REAL DEFAULT 0, ip TEXT DEFAULT '',
            command TEXT, command_id TEXT, expires REAL DEFAULT 0)""")
    print(f"Operator login: fleet. Password file: {DATA / 'operator.password'}")


def enroll(name, namespace, db=None):
    if not NAME.fullmatch(name) or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", namespace):
        raise ValueError("Invalid robot name or ROS namespace")
    pairing = DATA / "pairings" / name
    token = secrets.token_urlsafe(32)
    pairing.mkdir(mode=0o700)
    try:
        for filename in ("tls.crt", "release.pub"):
            shutil.copyfile(DATA / filename, pairing / filename)
        (pairing / "robot.json").write_text(json.dumps(dict(
            name=name, namespace=namespace, token=token,
            url=f"https://{(DATA / 'host').read_text()}:8443")))
        if db is None:
            with database() as connection:
                connection.execute("INSERT INTO robots(name,credential) VALUES (?,?)", (name, digest(token)))
        else:
            db.execute("INSERT INTO robots(name,credential) VALUES (?,?)", (name, digest(token)))
    except Exception:
        shutil.rmtree(pairing)
        raise
    print(f"Copy this private pairing directory to {name}: {pairing}")


def pairing_table(db):
    # Also migrate fleets created before network pairing was introduced.
    db.execute("""CREATE TABLE IF NOT EXISTS pairing_codes (
        credential TEXT PRIMARY KEY, expires REAL NOT NULL, name TEXT, namespace TEXT)""")


def publish(version, source, health_topic, required_debs=()):
    if not VERSION.fullmatch(version) or version == BASELINE:
        raise ValueError("Choose a unique release version other than 'local'")
    if health_topic and not re.fullmatch(r"[A-Za-z_][A-Za-z_0-9]*(/[A-Za-z_][A-Za-z_0-9]*)*", health_topic):
        raise ValueError("Health topic must be relative to the robot namespace")
    if any(not re.fullmatch(r"[a-z0-9][a-z0-9+.\-]+", pkg) for pkg in required_debs):
        raise ValueError("Invalid Debian package name")
    source = source.resolve(strict=True)
    if DATA.is_relative_to(source):
        raise ValueError("Select the workspace src directory, excluding private fleet data")
    if not list(source.rglob("package.xml")):
        raise ValueError("Point --src at a ROS workspace source directory")
    releases = DATA / "releases"
    with tempfile.TemporaryDirectory(dir=releases, prefix=".publish-") as tmp:
        stage = Path(tmp)
        archive = stage / "source.tar.gz"
        with tarfile.open(archive, "w:gz", dereference=True) as tar:
            for parent, dirs, files in os.walk(source):
                dirs[:] = sorted(d for d in dirs if not d.startswith(".") and
                                 d not in {"build", "install", "log", "__pycache__"})
                for filename in sorted(files):
                    path = Path(parent) / filename
                    if filename.startswith(".") or path.suffix == ".pyc":
                        continue
                    if not path.resolve().is_relative_to(source) or not path.is_file():
                        raise ValueError(f"Unsupported source file: {path}")
                    tar.add(path, arcname=str(path.relative_to(source)), recursive=False)
        if archive.stat().st_size > 128 * 1024**2:
            raise ValueError("Compressed release exceeds 128 MiB")
        sha = hashlib.sha256(archive.read_bytes()).hexdigest()
        manifest = stage / "manifest"
        manifest.write_text(json.dumps(dict(version=version, sha256=sha, health_topic=health_topic,
                                            required_debs=sorted(set(required_debs)))))
        sig = subprocess.check_output(["openssl", "pkeyutl", "-sign", "-rawin", "-inkey",
                                       DATA / "release.key", "-in", manifest])
        (stage / "signature").write_text(base64.b64encode(sig).decode())
        stage.rename(releases / version)
    print(f"Published {version}. Assign it from a robot card.")


def operator(credentials: HTTPBasicCredentials = Depends(basic)):
    password = (DATA / "operator.password").read_text().strip()
    if credentials.username != "fleet" or not hmac.compare_digest(
            digest(credentials.password), digest(password)):
        raise HTTPException(401, "Operator login required", headers={"WWW-Authenticate": "Basic"})


@app.post("/pairing-code", dependencies=[Depends(operator)])
def pairing_code(request: Request):
    if request.headers.get("x-fleet-control") != "1":
        raise HTTPException(403, "Use the fleet dashboard")
    token = secrets.token_urlsafe(32)
    with database() as db:
        pairing_table(db)
        db.execute("DELETE FROM pairing_codes WHERE expires < ?", (time.time(),))
        db.execute("INSERT INTO pairing_codes(credential,expires) VALUES (?,?)",
                   (digest(token), time.time() + PAIRING_TTL))
    fingerprint = hashlib.sha256((DATA / "tls.crt").read_bytes()).hexdigest()
    return JSONResponse({"code": fingerprint + "." + token, "expires_in": PAIRING_TTL},
                        headers={"Cache-Control": "no-store"})


class PairingRequest(BaseModel):
    code: str = Field(min_length=40, max_length=128)
    name: str = Field(pattern=r"^[a-z0-9][a-z0-9_-]{0,39}$")
    namespace: str = Field(pattern=r"^[a-zA-Z_][a-zA-Z_0-9]*$", max_length=64)


@app.post("/pair")
def pair_robot(value: PairingRequest):
    with pairing_lock, database() as db:
        pairing_table(db)
        db.execute("BEGIN IMMEDIATE")
        ticket = db.execute("SELECT * FROM pairing_codes WHERE credential=?",
                            (digest(value.code),)).fetchone()
        if not ticket or ticket["expires"] < time.time():
            raise HTTPException(403, "Pairing code expired or invalid; generate a new code in Fleet controls")
        if ticket["name"]:
            # A dropped response can be retried, but the code cannot enroll another robot.
            if (ticket["name"], ticket["namespace"]) != (value.name, value.namespace):
                raise HTTPException(409, "Pairing code has already been used for another robot")
        else:
            existing_robot = db.execute("SELECT * FROM robots WHERE name=?", (value.name,)).fetchone()
            if existing_robot:
                # Manual enrollment may have created credentials before the robot
                # received them. Complete that first installation without rotating keys.
                if existing_robot["seen"]:
                    raise HTTPException(409, "Robot has already connected; reuse its installed pairing")
                try:
                    config = json.loads((DATA / "pairings" / value.name / "robot.json").read_text())
                    valid = (config["name"] == value.name and
                             hmac.compare_digest(digest(config["token"]), existing_robot["credential"]))
                except (OSError, ValueError, KeyError, TypeError):
                    valid = False
                if not valid:
                    raise HTTPException(409, "Saved robot pairing is missing or inconsistent; restore its backup")
                if config.get("namespace") != value.namespace:
                    raise HTTPException(409, "Robot is enrolled with namespace " +
                                        str(config.get("namespace")) + "; rerun the installer with --namespace")
            else:
                for existing in (DATA / "pairings").glob("*/robot.json"):
                    if json.loads(existing.read_text())["namespace"] == value.namespace:
                        raise HTTPException(409, "ROS namespace already assigned; choose --namespace")
                enroll(value.name, value.namespace, db=db)
            db.execute("UPDATE pairing_codes SET name=?,namespace=? WHERE credential=?",
                       (value.name, value.namespace, digest(value.code)))
        pairing = DATA / "pairings" / value.name
        return JSONResponse(
            {part: (pairing / part).read_text() for part in ("robot.json", "tls.crt", "release.pub")},
            headers={"Cache-Control": "no-store"})


def robot_auth(db, name, request):
    robot = db.execute("SELECT * FROM robots WHERE name=?", (name,)).fetchone()
    header = request.headers.get("authorization", "")
    if not header.startswith("Bearer ") or not robot or not hmac.compare_digest(
            robot["credential"], digest(header[7:])):
        raise HTTPException(401, "Invalid robot credential")
    return robot


class Report(BaseModel):
    state: Literal["running", "starting", "stopping", "stopped", "failed", "unknown"]
    active: str = Field(max_length=64)
    staged: str = Field(max_length=64)
    detail: str = Field(max_length=1200)
    logs: str = Field(max_length=8192)
    ack: str = Field(max_length=40)
    domain: int


@app.post("/agent/{name}")
def poll(name: str, report: Report, request: Request):
    now = time.time()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = robot_auth(db, name, request)
        db.execute("UPDATE robots SET report=?,seen=?,ip=? WHERE name=?",
                   (report.model_dump_json(), now, request.client.host, name))
        pending = row["command"] and row["command_id"] != report.ack and row["expires"] > now
        if row["command"] and not pending:
            db.execute("UPDATE robots SET command=NULL WHERE name=?", (name,))
        return dict(assigned=row["assigned"], command=row["command"] if pending else None,
                    id=row["command_id"], expires=row["expires"])


@app.get("/agent/{name}/release/{version}/{part}")
def download(name: str, version: str, part: Literal["manifest", "signature", "source.tar.gz"], request: Request):
    with database() as db:
        row = robot_auth(db, name, request)
    if version != row["assigned"] or not VERSION.fullmatch(version):
        raise HTTPException(404)
    path = DATA / "releases" / version / part
    if not path.is_file():
        raise HTTPException(404)
    return FileResponse(path)


class DriveInput(BaseModel):
    session: str = Field(max_length=64)
    sequence: int = Field(ge=1)
    direction: Literal["forward", "reverse", "left", "right", "stop", "close"]


def drive_available(name, now):
    return now - drive_receivers.get(name, (float("-inf"), ""))[0] < 2


@app.post("/fleet/{name}/drive/open", dependencies=[Depends(operator)])
def open_drive(name: str, request: Request):
    if request.headers.get("x-fleet-control") != "1":
        raise HTTPException(403)
    with database() as db:
        row = db.execute("SELECT * FROM robots WHERE name=?", (name,)).fetchone()
    if not row or time.time() - row["seen"] >= ONLINE or json.loads(row["report"]).get("state") != "running":
        raise HTTPException(409, "Bringup must be running")
    with drive_lock:
        now = time.monotonic()
        if not drive_available(name, now):
            raise HTTPException(409, "Robot drive receiver is offline")
        if name in drive_sessions and drive_sessions[name]["until"] > now:
            raise HTTPException(409, "Another control panel is open")
        session = secrets.token_urlsafe(24)
        drive_sessions[name] = dict(session=session, sequence=0, direction="stop", until=now + DRIVE_TTL)
        return {"session": session}


@app.post("/fleet/{name}/drive/input", dependencies=[Depends(operator)])
def drive_input(name: str, value: DriveInput, request: Request):
    if request.headers.get("x-fleet-control") != "1":
        raise HTTPException(403)
    with drive_lock:
        now = time.monotonic()
        current = drive_sessions.get(name)
        if (not current or current["session"] != value.session or current["until"] <= now
                or not drive_available(name, now)):
            raise HTTPException(409, "Control expired. Close and reopen the panel.")
        if value.sequence > current["sequence"]:
            if value.direction == "close":
                del drive_sessions[name]
            else:
                current.update(direction=value.direction, sequence=value.sequence, until=now + DRIVE_TTL)
    return {"ok": True}


@app.post("/agent/{name}/drive/{receiver}")
def read_drive(name: str, receiver: str, request: Request):
    with database() as db:
        robot_auth(db, name, request)
    with drive_lock:
        now = time.monotonic()
        last, previous = drive_receivers.get(name, (0, ""))
        if previous != receiver or now - last >= 2:
            drive_sessions.pop(name, None)
        drive_receivers[name] = (now, receiver)
        current = drive_sessions.get(name)
        if current and current["until"] > now:
            return dict(direction=current["direction"], ttl=current["until"] - now, panel=True)
        return dict(direction="stop", ttl=0, panel=False)


class Intent(BaseModel):
    action: Literal["start", "stop", "assign"]
    version: str = ""


@app.post("/fleet/{name}", dependencies=[Depends(operator)])
def control(name: str, intent: Intent, request: Request):
    if request.headers.get("x-fleet-control") != "1":
        raise HTTPException(403, "Use the fleet dashboard")
    now = time.time()
    with database() as db:
        db.execute("BEGIN IMMEDIATE")
        row = db.execute("SELECT * FROM robots WHERE name=?", (name,)).fetchone()
        if not row:
            raise HTTPException(404)
        if intent.action == "assign":
            if intent.version != BASELINE and (not VERSION.fullmatch(intent.version) or
                    not (DATA / "releases" / intent.version / "manifest").is_file()):
                raise HTTPException(400, "Unknown release")
            db.execute("UPDATE robots SET assigned=?,command=NULL WHERE name=?", (intent.version, name))
        else:
            if now - row["seen"] >= ONLINE:
                raise HTTPException(409, "Robot is offline")
            report = json.loads(row["report"])
            if intent.action == "start" and report.get("staged") != row["assigned"]:
                raise HTTPException(409, "Assigned release is not ready")
            db.execute("UPDATE robots SET command=?,command_id=?,expires=? WHERE name=?",
                       (intent.action, uuid4().hex, now + COMMAND_TTL, name))
    if intent.action == "stop":
        with drive_lock:
            drive_sessions.pop(name, None)
    return {"ok": True}


@app.get("/fleet/{name}/logs", dependencies=[Depends(operator)])
def logs(name: str):
    with database() as db:
        row = db.execute("SELECT report FROM robots WHERE name=?", (name,)).fetchone()
    if not row:
        raise HTTPException(404)
    return {"logs": json.loads(row["report"]).get("logs", "")}


@app.get("/", dependencies=[Depends(operator)])
def dashboard(request: Request, fragment: str | None = None):
    now = time.time()
    entries = []
    with database() as db:
        for row in db.execute("SELECT * FROM robots ORDER BY seen DESC, name"):
            report = json.loads(row["report"])
            seen = datetime.fromtimestamp(row["seen"], timezone.utc)
            pending = row["command"] if row["expires"] > now else None
            entries.append(dict(name=row["name"], ip=row["ip"] or "—", online=now-row["seen"] < ONLINE,
                                ros_domain_id=report.get("domain", "—"), report=report,
                                drive_ready=drive_available(row["name"], time.monotonic()),
                                assigned=row["assigned"], pending=pending, last_seen_iso=seen.isoformat()
                                if row["seen"] else "", last_seen_label=seen.isoformat() if row["seen"] else "Never"))
    online = sum(e["online"] for e in entries)
    releases = sorted(d.name for d in (DATA / "releases").iterdir() if VERSION.fullmatch(d.name)
                      and (d / "signature").is_file() and (d / "manifest").is_file())
    return templates.TemplateResponse(request=request, name="robots.html" if fragment == "robots" else "index.html",
                                      context=dict(robots=entries, online=online, offline=len(entries)-online,
                                                   fleet=True, releases=[BASELINE, *releases]),
                                      headers={"Cache-Control": "no-store"})


if __name__ == "__main__":
    os.umask(0o077)
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="action", required=True)
    commands.add_parser("init").add_argument("--host", default="tb3.local")
    register = commands.add_parser("enroll")
    register.add_argument("name")
    register.add_argument("--namespace", required=True)
    release = commands.add_parser("publish")
    release.add_argument("version")
    release.add_argument("--src", type=Path, required=True)
    release.add_argument("--health-topic", default="")
    release.add_argument("--require-deb", action="append", default=[], metavar="PACKAGE")
    commands.add_parser("serve")
    args = cli.parse_args()
    if args.action == "init":
        init(args.host)
    elif args.action == "enroll":
        enroll(args.name, args.namespace)
    elif args.action == "publish":
        publish(args.version, args.src, args.health_topic, args.require_deb)
    else:
        import uvicorn
        uvicorn.run(app, host="0.0.0.0", port=8443, ssl_certfile=str(DATA / "tls.crt"),
                    ssl_keyfile=str(DATA / "tls.key"), proxy_headers=False, ws="none")
