"""Exercise the fleet API, signed delivery, ROS build and supervisor without hardware."""

import base64
import importlib.util
import json
from pathlib import Path
import subprocess
import socket
import ssl
import threading
import time

from urllib.error import HTTPError
from urllib.request import build_opener, HTTPSHandler, ProxyHandler, Request

import pytest
import uvicorn

HERE = Path(__file__).resolve().parents[1]
ROOT = HERE.parents[1]
BOOT = ROOT / "src/robots_bringup/boot"


def load(name, file):
    spec = importlib.util.spec_from_file_location(name, file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


fleet = load("fleet", HERE / "fleet.py")
agent = load("agent", BOOT / "fleet-agent.py")


@pytest.fixture
def server(tmp_path, monkeypatch):
    data = tmp_path / "fleet"
    monkeypatch.setattr(fleet, "DATA", data)
    fleet.init("localhost")
    config = uvicorn.Config(fleet.app, ssl_certfile=str(data / "tls.crt"),
                            ssl_keyfile=str(data / "tls.key"), log_level="error", ws="none")
    service = uvicorn.Server(config)
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        url = f"https://localhost:{sock.getsockname()[1]}"
        thread = threading.Thread(target=service.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(500):
                if service.started:
                    break
                time.sleep(0.01)
            assert service.started
            yield url, data
        finally:
            service.should_exit = True
            thread.join(timeout=10)


@pytest.fixture
def api(server):
    url, data = server
    client = build_opener(ProxyHandler({}), HTTPSHandler(
        context=ssl.create_default_context(cafile=str(data / "tls.crt"))))

    def call(method, path, payload=None, headers=None):
        body = json.dumps(payload).encode() if payload is not None else None
        req = Request(url + path, data=body, method=method,
                      headers={"Content-Type": "application/json", **(headers or {})})
        try:
            response = client.open(req, timeout=5)
        except HTTPError as exc:
            response = exc
        with response:
            return response.status, response.read()

    return call


@pytest.mark.ros
def test_fleet_workflow(tmp_path, monkeypatch, server, api):
    url, data = server
    fleet.enroll("blinky", "tb3_0")
    fleet.enroll("inky", "tb3_1")
    pairing = data / "pairings/blinky"
    cfg = json.loads((pairing / "robot.json").read_text())
    cfg["url"] = url
    (pairing / "robot.json").write_text(json.dumps(cfg))
    token = {"authorization": "Bearer " + cfg["token"]}
    password = (data / "operator.password").read_text()
    auth = {"authorization": "Basic " + base64.b64encode(("fleet:" + password).encode()).decode()}
    operator = {**auth, "x-fleet-control": "1"}
    assert api("GET", "/")[0] == 401
    assert b"Start bringup" in api("GET", "/", headers=auth)[1]
    command = "/fleet/blinky"
    assert api("POST", command, {"action": "start"}, auth)[0] == 403
    assert api("POST", command, {"action": "start"}, operator)[0] == 409
    fleet.publish("v1", ROOT / "src", "camera/image_raw", ["bash"])
    assert api("POST", command, {"action": "assign", "version": "v1"}, operator)[0] == 200
    report = dict(state="stopped", active="local", staged="local", detail="", logs="test log",
                  ack="", domain=77)
    assert api("POST", "/agent/inky", report, token)[0] == 401
    assert json.loads(api("POST", "/agent/blinky", report, token)[1])["assigned"] == "v1"
    assert api("POST", command, {"action": "start"}, operator)[0] == 409

    local = tmp_path / "robot"
    (local / "releases").mkdir(parents=True)
    (local / "active").write_text("local")
    monkeypatch.setattr(agent, "CONFIG", pairing)
    monkeypatch.setattr(agent, "ROOT", local)
    monkeypatch.setattr(agent, "ROS", str(BOOT / "fleet-ros.sh"))
    monkeypatch.setenv("TB3_BASE_SETUP", "/opt/ros/humble/setup.bash")
    robot = agent.Agent()

    signature = data / "releases/v1/signature"
    original = signature.read_bytes()
    signature.write_bytes(base64.b64encode(bytes(64)))
    with pytest.raises(subprocess.CalledProcessError):
        robot.stage("v1")
    assert not robot.ready("v1")
    signature.write_bytes(original)
    archive = data / "releases/v1/source.tar.gz"
    good_archive = archive.read_bytes()
    archive.write_bytes(good_archive + b"bad")
    with pytest.raises(ValueError, match="checksum"):
        robot.stage("v1")
    assert not robot.ready("v1")
    archive.write_bytes(good_archive)
    robot.stage("v1")
    assert robot.ready("v1")
    assert (local / "releases/v1/install/local_setup.bash").is_file()
    report["staged"] = "v1"
    api("POST", "/agent/blinky", report, token)
    assert api("POST", command, {"action": "start"}, operator)[0] == 200
    reply = json.loads(api("POST", "/agent/blinky", report, token)[1])
    calls = []
    monkeypatch.setattr(agent, "service", calls.append)
    monkeypatch.setattr(agent, "service_state", lambda: "stopped")
    robot.command(reply, "v1")
    robot.command(reply, "v1")
    assert calls == ["start"]
    assert agent.read(local / "active") == "v1"
    robot.check_start()
    assert calls == ["start", "stop"]
    assert agent.read(local / "active") == "local"
    report["ack"] = reply["id"]
    assert json.loads(api("POST", "/agent/blinky", report, token)[1])["command"] is None
    assert api("POST", command, {"action": "stop"}, operator)[0] == 200
    reply = json.loads(api("POST", "/agent/blinky", report, token)[1])
    robot.command(reply, "v1")
    assert calls[-2:] == ["stop", "stop"]
    with fleet.database() as db:
        db.execute("UPDATE robots SET expires=? WHERE name='blinky'", (time.time() - 1,))
    assert json.loads(api("POST", "/agent/blinky", report, token)[1])["command"] is None
    assert json.loads(api("GET", command + "/logs", headers=auth)[1])["logs"] == "test log"


def test_drive_sessions(server, api):
    _, data = server
    fleet.enroll("timmy", "tb3_0")
    fleet.enroll("shark", "tb3_1")
    cfg = json.loads((data / "pairings/timmy/robot.json").read_text())
    token = {"authorization": "Bearer " + cfg["token"]}
    password = (data / "operator.password").read_text()
    auth = {"authorization": "Basic " + base64.b64encode(("fleet:" + password).encode()).decode(),
            "x-fleet-control": "1"}
    path = "/fleet/timmy/drive"
    receiver = "/agent/timmy/drive/receiver1"
    report = dict(state="running", active="local", staged="local", detail="", logs="", ack="", domain=77)
    assert api("POST", "/agent/timmy", report, token)[0] == 200
    assert api("POST", path + "/open", headers=auth)[0] == 409
    assert api("POST", "/agent/shark/drive/receiver1", headers=token)[0] == 401
    assert json.loads(api("POST", receiver, headers=token)[1])["direction"] == "stop"
    assert api("POST", path + "/open")[0] == 401
    session = json.loads(api("POST", path + "/open", headers=auth)[1])["session"]
    assert api("POST", path + "/open", headers=auth)[0] == 409

    def send(seq, direction):
        return api("POST", path + "/input", dict(session=session, sequence=seq, direction=direction), auth)[0]

    for seq, direction in enumerate(["forward", "left", "reverse", "right", "stop"], 1):
        assert send(seq, direction) == 200
        assert json.loads(api("POST", receiver, headers=token)[1])["direction"] == direction
    assert send(1, "forward") == 200  # A delayed keydown cannot undo a later keyup.
    assert json.loads(api("POST", receiver, headers=token)[1])["direction"] == "stop"
    assert send(6, "forward") == 200
    time.sleep(fleet.DRIVE_TTL + 0.01)
    assert json.loads(api("POST", receiver, headers=token)[1])["direction"] == "stop"
    assert send(7, "forward") == 409
    session = json.loads(api("POST", path + "/open", headers=auth)[1])["session"]
    assert send(1, "forward") == 200
    assert json.loads(api("POST", "/agent/timmy/drive/receiver2", headers=token)[1])["direction"] == "stop"
    assert send(2, "forward") == 409
    session = json.loads(api("POST", path + "/open", headers=auth)[1])["session"]
    assert send(1, "close") == 200
    assert send(2, "reverse") == 409


def test_network_pairing(server, api):
    _, data = server
    password = (data / "operator.password").read_text()
    auth = {"authorization": "Basic " + base64.b64encode(("fleet:" + password).encode()).decode(),
            "x-fleet-control": "1"}
    assert api("POST", "/pairing-code")[0] == 401
    assert api("POST", "/pairing-code", headers={"authorization": auth["authorization"]})[0] == 403
    status, payload = api("POST", "/pairing-code", headers=auth)
    assert status == 200
    code = json.loads(payload)["code"]
    fingerprint, token = code.split(".")
    import hashlib
    assert fingerprint == hashlib.sha256((data / "tls.crt").read_bytes()).hexdigest()
    request = dict(code=token, name="blinky", namespace="robot_blinky")
    assert api("POST", "/pair", {**request, "code": "x" * 43})[0] == 403
    status, payload = api("POST", "/pair", request)
    assert status == 200
    files = json.loads(payload)
    config = json.loads(files["robot.json"])
    assert config["name"] == "blinky"
    assert config["namespace"] == "robot_blinky"
    assert files["tls.crt"] == (data / "tls.crt").read_text()
    # Retry a lost response without creating another identity or rotating its token.
    assert json.loads(api("POST", "/pair", request)[1]) == files
    assert api("POST", "/pair", {**request, "name": "inky"})[0] == 409
    other = json.loads(api("POST", "/pairing-code", headers=auth)[1])["code"].split(".")[1]
    assert json.loads(api("POST", "/pair", {**request, "code": other})[1]) == files
    assert api("POST", "/pair", {**request, "code": other, "name": "inky"})[0] == 409
    with fleet.database() as db:
        db.execute("UPDATE pairing_codes SET expires=0")
    assert api("POST", "/pair", request)[0] == 403


def test_pairing_completes_manual_enrollment(server, api):
    _, data = server
    fleet.enroll("blinky", "tb3_0")
    pairing = data / "pairings/blinky/robot.json"
    original = pairing.read_bytes()
    cfg = json.loads(original)
    password = (data / "operator.password").read_text()
    auth = {"authorization": "Basic " + base64.b64encode(("fleet:" + password).encode()).decode(),
            "x-fleet-control": "1"}

    def new_code():
        return json.loads(api("POST", "/pairing-code", headers=auth)[1])["code"].split(".")[1]

    code = new_code()
    request = dict(code=code, name="blinky", namespace="tb3_0")
    assert api("POST", "/pair", {**request, "namespace": "wrong_namespace"})[0] == 409
    status, payload = api("POST", "/pair", request)
    assert status == 200
    assert json.loads(payload)["robot.json"].encode() == original
    assert pairing.read_bytes() == original
    with fleet.database() as db:
        assert db.execute("SELECT COUNT(*) FROM robots").fetchone()[0] == 1
    token = {"authorization": "Bearer " + cfg["token"]}
    report = dict(state="stopped", active="local", staged="local", detail="", logs="", ack="", domain=77)
    assert api("POST", "/agent/blinky", report, token)[0] == 200
    assert api("POST", "/pair", {**request, "code": new_code()})[0] == 409
    # The original code can still retry the same transfer after first check-in.
    assert api("POST", "/pair", request)[0] == 200


def test_pairing_client_pins_certificate(tmp_path, monkeypatch):
    import hashlib
    import io
    pair = load("pair_robot", HERE / "robot/pair.py")
    certificate = b"an untrusted certificate"
    calls = []

    class Public:
        def open(self, url, timeout):
            calls.append(url)
            return io.BytesIO(certificate)

    monkeypatch.setattr(pair, "build_opener", lambda *args: Public())
    code = hashlib.sha256(b"a different certificate").hexdigest() + "." + "x" * 43
    with pytest.raises(ValueError, match="certificate does not match"):
        pair.pair("blinky", "robot_blinky", tmp_path / "pairing", code)
    assert calls == ["http://tb3.local:8000/fleet-certificate"]
    assert not (tmp_path / "pairing").exists()


def test_pairing_client_downloads_credentials(server, api, tmp_path, monkeypatch):
    import io
    url, data = server
    password = (data / "operator.password").read_text()
    auth = {"authorization": "Basic " + base64.b64encode(("fleet:" + password).encode()).decode(),
            "x-fleet-control": "1"}
    code = json.loads(api("POST", "/pairing-code", headers=auth)[1])["code"]
    pair = load("pair_robot", HERE / "robot/pair.py")
    original = pair.build_opener
    calls = []

    class Public:
        def open(self, request, timeout):
            assert request == "http://localhost:8000/fleet-certificate"
            return io.BytesIO((data / "tls.crt").read_bytes())

    def opener(*handlers):
        calls.append(handlers)
        if len(calls) == 1:
            return Public()
        client = original(*handlers)

        class Secure:
            def open(self, request, timeout):
                # Exercise real pinned HTTPS using the test server's ephemeral port.
                assert request.full_url == "https://localhost:8443/pair"
                request.full_url = url + "/pair"
                return client.open(request, timeout=timeout)

        return Secure()

    monkeypatch.setattr(pair, "build_opener", opener)
    destination = tmp_path / "downloaded"
    pair.pair("blinky", "robot_blinky", destination, code, "localhost")
    assert len(calls) == 2
    for filename in ("robot.json", "tls.crt", "release.pub"):
        assert (destination / filename).read_bytes() == (data / "pairings/blinky" / filename).read_bytes()
        assert (destination / filename).stat().st_mode & 0o777 == 0o600
