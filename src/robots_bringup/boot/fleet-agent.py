"""Outbound-only agent for one enrolled TurtleBot. Runs as the tb3-fleet user."""

import base64
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import logging
import os
from pathlib import Path
import re
import shutil
import ssl
import subprocess
import tarfile
import tempfile
import time
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request

CONFIG = Path("/etc/tb3-fleet")
ROOT = Path("/var/lib/tb3-fleet")
ROS = "/usr/local/lib/tb3-fleet/fleet-ros.sh"
UNIT = "robot-bringup.service"
LIMIT = 128 * 1024**2
VERSION = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,63}")


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(value)
    tmp.replace(path)


def read(path, default=""):
    return path.read_text().strip() if path.exists() else default


def service_state():
    result = subprocess.run(["systemctl", "show", "-p", "ActiveState", "--value", UNIT],
                            capture_output=True, text=True, timeout=5)
    return {"active": "running", "activating": "starting", "deactivating": "stopping",
            "inactive": "stopped", "failed": "failed"}.get(result.stdout.strip(), "unknown")


def service(action):
    subprocess.run(["sudo", "-n", "/usr/bin/systemctl", action, UNIT], check=True, timeout=45)


def extract(archive, target):
    total = 0
    with tarfile.open(archive, "r:gz") as tar:
        for index, member in enumerate(tar):
            path = target / member.name
            total += member.size
            if (not member.isfile() or Path(member.name).is_absolute()
                    or ".." in Path(member.name).parts
                    or total > 512 * 1024**2 or index >= 50000):
                raise ValueError("Invalid or oversized source archive")
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("xb") as dest, tar.extractfile(member) as src:
                shutil.copyfileobj(src, dest)
            path.chmod(0o755 if member.mode & 0o111 else 0o644)


class Agent:
    def __init__(self):
        cfg = json.loads((CONFIG / "robot.json").read_text())
        self.base = cfg["url"] + "/agent/" + cfg["name"]
        self.token = cfg["token"]
        self.http = build_opener(ProxyHandler({}), HTTPSHandler(
            context=ssl.create_default_context(cafile=str(CONFIG / "tls.crt"))))
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None
        self.building = ""
        self.retry_at = 0
        self.detail = read(ROOT / "detail")
        self.probe = None

    def request(self, suffix="", payload=None):
        data = json.dumps(payload).encode() if payload is not None else None
        req = Request(self.base + suffix, data=data, headers={
            "Authorization": "Bearer " + self.token, "Content-Type": "application/json"})
        return self.http.open(req, timeout=8)

    def stage(self, version):
        dest = ROOT / "releases" / version
        if dest.exists():
            shutil.rmtree(dest)  # Only an incomplete build reaches this worker.
        dest.mkdir()
        prefix = f"/release/{version}/"
        with tempfile.TemporaryDirectory() as work:
            tmp = Path(work)
            for part in ("manifest", "signature"):
                with self.request(prefix + part) as response:
                    data = response.read(8193)
                if len(data) > 8192:
                    raise ValueError("Oversized release metadata")
                if part == "signature":
                    data = base64.b64decode(data, validate=True)
                (tmp / part).write_bytes(data)
            subprocess.run(["openssl", "pkeyutl", "-verify", "-rawin", "-pubin", "-inkey",
                            CONFIG / "release.pub", "-in", tmp / "manifest",
                            "-sigfile", tmp / "signature"],
                           check=True)
            manifest = json.loads((tmp / "manifest").read_text())
            if manifest["version"] != version:
                raise ValueError("Release version mismatch")
            for package in manifest.get("required_debs", []):
                query = ["dpkg-query", "-W", "-f=${db:Status-Status}", "--", package]
                status = subprocess.run(query, capture_output=True, text=True)
                if status.returncode or status.stdout != "installed":
                    raise RuntimeError(f"Missing required Debian package: {package}")
            checksum = hashlib.sha256()
            archive = tmp / "source"
            with self.request(prefix + "source.tar.gz") as response, archive.open("wb") as out:
                while chunk := response.read(65536):
                    out.write(chunk)
                    if out.tell() > LIMIT:
                        raise ValueError("Release exceeds size limit")
                    checksum.update(chunk)
            if checksum.hexdigest() != manifest["sha256"]:
                raise ValueError("Release checksum mismatch")
            extract(archive, dest / "src")
            with (dest / "build.log").open("wb") as output:
                result = subprocess.run([ROS, "build", dest], stdout=output,
                                        stderr=subprocess.STDOUT)
            if result.returncode:
                raise RuntimeError("Build failed: " + tail(dest / "build.log", 800))
            save(dest / "ready", json.dumps(manifest))

    def ready(self, version):
        return version == "local" or (ROOT / "releases" / version / "ready").is_file()

    def update_stage(self, assigned):
        if self.job and self.job.done():
            try:
                self.job.result()
                self.detail = f"{self.building} ready"
            except Exception as exc:
                self.detail = str(exc)[-1000:]
                self.retry_at = time.monotonic() + 60
            self.job = None
        if not self.job and not self.ready(assigned):
            if assigned != self.building or time.monotonic() >= self.retry_at:
                self.detail = f"Building {assigned}"
                self.building = assigned
                self.job = self.pool.submit(self.stage, assigned)

    def cancel_probe(self):
        if self.probe:
            self.probe.kill()
            self.probe.wait()
            self.probe = None

    def check_start(self):
        # Persist the previous version so a restarted agent can finish the health check.
        record = ROOT / "starting"
        if not record.exists():
            return
        prev, deadline, topic = json.loads(record.read_text())
        state = service_state()
        if topic and not self.probe and state == "running":
            self.probe = subprocess.Popen([ROS, "health", topic], stdout=subprocess.DEVNULL,
                                          stderr=subprocess.DEVNULL)
        if state == "running" and ((topic and self.probe and self.probe.poll() == 0) or
                                   (not topic and time.time() >= deadline - 25)):
            self.detail = "Bringup healthy" if topic else "Bringup running"
            self.cancel_probe()
        elif state in {"failed", "stopped"} or time.time() >= deadline:
            self.cancel_probe()
            service("stop")
            save(ROOT / "active", prev)
            self.detail = f"Startup check failed. Restored {prev}; bringup stopped."
        else:
            return
        save(ROOT / "detail", self.detail)
        record.unlink()

    def command(self, reply, assigned):
        if (not reply["command"] or reply["id"] == read(ROOT / "ack") or
                time.time() >= reply["expires"]):
            return
        save(ROOT / "ack", reply["id"])
        try:
            if reply["command"] == "stop":
                self.cancel_probe()
                (ROOT / "starting").unlink(missing_ok=True)
                service("stop")
                self.detail = "Bringup stopped"
            elif reply["command"] == "start" and self.ready(assigned):
                if service_state() not in {"stopped", "failed"}:
                    self.detail = "Stop bringup before starting another release"
                else:
                    previous = read(ROOT / "active")
                    topic = "" if assigned == "local" else json.loads(
                        (ROOT / "releases" / assigned / "ready").read_text())["health_topic"]
                    save(ROOT / "starting", json.dumps([previous, time.time() + 30, topic]))
                    save(ROOT / "active", assigned)
                    service("start")
                    self.detail = "Checking bringup startup"
        except Exception as exc:
            self.detail = str(exc)
        save(ROOT / "detail", self.detail)

    def run(self):
        assigned = "local"
        while True:
            try:
                self.check_start()
                journal = ["journalctl", "--no-pager", "-q", "-n", "25", "-u", UNIT]
                result = subprocess.run(journal, capture_output=True, text=True,
                                        errors="replace", timeout=4)
                state = service_state()
                report = dict(state="starting" if (ROOT / "starting").exists() else state,
                              active=read(ROOT / "active"),
                              staged=assigned if self.ready(assigned) else "",
                              detail=self.detail[-1200:], logs=result.stdout[-8192:],
                              domain=int(os.environ["ROS_DOMAIN_ID"]), ack=read(ROOT / "ack"))
                with self.request(payload=report) as response:
                    reply = json.load(response)
                assigned = reply["assigned"]
                if not VERSION.fullmatch(assigned):
                    raise ValueError("Invalid release name")
                self.update_stage(assigned)
                self.command(reply, assigned)
            except Exception as exc:
                logging.warning("Fleet check-in: %s", exc)
            time.sleep(2)


def tail(path, count):
    with path.open("rb") as stream:
        stream.seek(max(0, path.stat().st_size - count))
        return stream.read().decode(errors="replace")


if __name__ == "__main__":
    (ROOT / "releases").mkdir(exist_ok=True)
    if not (ROOT / "active").exists():
        save(ROOT / "active", "local")
    Agent().run()
