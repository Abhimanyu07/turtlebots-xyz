"""Exercise installer orchestration with temporary system paths and fake services."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


BOOT = Path(__file__).resolve().parents[3] / "src/robots_bringup/boot"


@pytest.mark.parametrize("directory_only", [False, True])
def test_install_and_reinstall(tmp_path, directory_only):
    workspace = tmp_path / "workspace"
    boot = workspace / "src/robots_bringup/boot"
    boot.mkdir(parents=True)
    (workspace / "install").mkdir()
    (workspace / "install/setup.bash").touch()
    config = tmp_path / "etc"
    config.mkdir()
    binaries = tmp_path / "bin"
    binaries.mkdir()

    def executable(name, body):
        path = binaries / name
        path.write_text(body)
        path.chmod(0o755)

    executable("id", "#!/bin/sh\necho 0\n")
    for name in ("systemctl", "curl", "colcon", "openssl", "visudo", "sudo"):
        executable(name, "#!/bin/sh\nexit 0\n")
    executable("install", f"#!{sys.executable}\n" +
               "import pathlib, shutil, sys\n" +
               "source, target = map(pathlib.Path, sys.argv[-2:])\n" +
               "target.parent.mkdir(parents=True, exist_ok=True)\n" +
               "shutil.copyfile(source, target)\n")
    source = (BOOT / "install-robot-ping.sh").read_text()
    source = source.replace("/etc/", str(config) + "/")
    source = source.replace("/usr/local/", str(tmp_path / "usr/local") + "/")
    script = boot / "install-robot-ping.sh"
    script.write_text(source)
    (boot / "robot-ping.sh").touch()
    (boot / "robot-ping.service").touch()
    (boot / "install-fleet.sh").write_text(
        "#!/bin/sh\npython3 - \"$1\" \"$2\" <<'PY'\n"
        "import json, os, sys\nfrom pathlib import Path\n"
        "cfg = json.loads((Path(sys.argv[1]) / 'robot.json').read_text())\n"
        "assert cfg['name'] == sys.argv[2]\n"
        "Path(os.environ['TEST_FLEET_LOG']).write_text(json.dumps(dict("
        "config=cfg, setup=os.environ['TB3_BASE_SETUP'])))\nPY\n")
    helper = workspace / "tb3_tools/tb3_ping/robot/pair.py"
    helper.parent.mkdir(parents=True)
    helper.write_text(
        "import json, os, sys\nfrom pathlib import Path\n"
        "assert not Path(os.environ['TEST_PAIR_LOG']).exists(), 'paired twice'\n"
        "Path(os.environ['TEST_PAIR_LOG']).touch()\n"
        "dest = Path(sys.argv[3]); dest.mkdir(parents=True)\n"
        "(dest / 'robot.json').write_text(json.dumps(dict(name=sys.argv[1], namespace=sys.argv[2])))\n")
    env = dict(os.environ, PATH=str(binaries) + os.pathsep + os.environ["PATH"],
               TEST_PAIR_LOG=str(tmp_path / "paired"), TEST_FLEET_LOG=str(tmp_path / "fleet.json"))
    env.pop("TB3_BASE_SETUP", None)
    command = ["sh", str(script), "blinky", "77", "--heartbeat", "true"]
    if directory_only:
        command.append("--directory-only")
    for _ in range(2):
        subprocess.run(command, env=env, check=True, capture_output=True, text=True, timeout=10)
    assert "ROBOT_NAME=blinky" in (config / "robot-ping.env").read_text()
    if directory_only:
        assert not (tmp_path / "paired").exists()
        assert not (tmp_path / "fleet.json").exists()
    else:
        result = json.loads((tmp_path / "fleet.json").read_text())
        assert result["config"] == dict(name="blinky", namespace="robot_blinky")
        assert result["setup"] == str(workspace / "install/setup.bash")
