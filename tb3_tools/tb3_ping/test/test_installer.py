"""Exercise installer orchestration with temporary system paths and fake services."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


BOOT = Path(__file__).resolve().parents[3] / "src/robots_bringup/boot"


def test_drive_uses_ros_underlay_without_private_workspace(tmp_path):
    underlay = tmp_path / "setup.bash"
    underlay.write_text('export DRIVE_UNDERLAY_LOADED=yes\n')
    python = tmp_path / "python3"
    python.write_text('#!/bin/sh\n'
                      'test "$DRIVE_UNDERLAY_LOADED" = yes || exit 1\n'
                      'test "$ROS_DOMAIN_ID" = 77 || exit 2\n'
                      'test "$ROBOT_NAMESPACE" = tb3_0 || exit 3\n'
                      'echo "$1"\n')
    python.chmod(0o755)
    script = tmp_path / "fleet-ros.sh"
    source = (BOOT / "fleet-ros.sh").read_text()
    source = source.replace("/opt/ros/humble/setup.bash", str(underlay))
    source = source.replace("/usr/bin/python3", str(python))
    script.write_text(source)
    env = dict(os.environ, TB3_BASE_SETUP=str(tmp_path / "private/setup.bash"),
               ROS_DOMAIN_ID="77", ROBOT_NAMESPACE="tb3_0")
    result = subprocess.run(["bash", str(script), "drive"], env=env,
                            capture_output=True, text=True, timeout=5)
    assert result.returncode == 0, result.stderr
    assert result.stdout.strip() == "/usr/local/lib/tb3-fleet/fleet-drive.py"
    # Bringup and builds must still source the configured local workspace.
    baseline = tmp_path / "baseline.bash"
    baseline.write_text('echo "local workspace selected"\nreturn 91\n')
    env["TB3_BASE_SETUP"] = str(baseline)
    for action in ("launch", "build", "health"):
        result = subprocess.run(["bash", str(script), action], env=env,
                                capture_output=True, text=True, timeout=5)
        assert result.returncode == 91
        assert result.stdout.strip() == "local workspace selected"


@pytest.mark.parametrize("bringup_running", [False, True])
def test_fleet_install_configures_ros_user_and_preserves_settings(tmp_path, bringup_running):
    boot = tmp_path / "boot"
    boot.mkdir()
    system = tmp_path / "system"
    (system / "etc/sudoers.d").mkdir(parents=True)
    binaries = tmp_path / "bin"
    binaries.mkdir()
    for source in BOOT.iterdir():
        if source.is_file():
            (boot / source.name).write_bytes(source.read_bytes())
    script = boot / "install-fleet.sh"
    source = script.read_text()
    for prefix in ("/etc/", "/var/lib/", "/usr/local/"):
        source = source.replace(prefix, str(system / prefix.lstrip("/")) + "/")
    script.write_text(source)

    def executable(name, body):
        path = binaries / name
        path.write_text(body)
        path.chmod(0o755)

    for command in ("id", "colcon", "openssl", "visudo", "sudo", "chown", "chmod"):
        executable(command, "#!/bin/sh\nexit 0\n")
    executable("systemctl", "#!/bin/sh\n"
               'echo "$*" >> "$TEST_SYSTEMCTL_LOG"\n'
               'if [ "$1" = is-active ]; then exit "$TEST_BRINGUP_STATUS"; fi\n')
    executable("install", f"#!{sys.executable}\n" +
               "import pathlib, shutil, sys\n"
               "args = sys.argv[1:]; directories = '-d' in args; paths = []\n"
               "while args:\n"
               "    value = args.pop(0)\n"
               "    if value in ('-m', '-o', '-g'): args.pop(0)\n"
               "    elif not value.startswith('-'): paths.append(pathlib.Path(value))\n"
               "if directories:\n"
               "    for path in paths: path.mkdir(parents=True, exist_ok=True)\n"
               "else:\n"
               "    target = paths[-1]\n"
               "    for source in paths[:-1]:\n"
               "        shutil.copyfile(source, target / source.name if target.is_dir() else target)\n")
    pairing = tmp_path / "pairing"
    pairing.mkdir()
    (pairing / "robot.json").write_text(json.dumps(dict(
        name="blinky", namespace="tb3_0", token="test", url="https://tb3.local:8443")))
    (pairing / "tls.crt").touch()
    (pairing / "release.pub").touch()
    log = tmp_path / "systemctl.log"
    env = dict(os.environ, PATH=str(binaries) + os.pathsep + os.environ["PATH"],
               SUDO_USER="maryam", TB3_BASE_SETUP="/home/maryam/workspace/install/setup.bash",
               TEST_SYSTEMCTL_LOG=str(log), TEST_BRINGUP_STATUS="0" if bringup_running else "3")
    env.pop("TB3_BRINGUP_USER", None)
    command = ["sh", str(script), str(pairing), "blinky"]
    subprocess.run(command, env=env, check=True, capture_output=True, timeout=10)
    units = system / "etc/systemd/system"
    assert (units / "robot-bringup.service.d/user.conf").read_text() == (
        units / "tb3-fleet-drive.service.d/user.conf").read_text()
    assert "User=maryam" in (units / "tb3-fleet-drive.service.d/user.conf").read_text()
    unit = (units / "tb3-fleet-drive.service").read_text()
    assert "SupplementaryGroups=tb3-fleet" in unit
    assert "HOME=" not in unit
    settings = system / "etc/tb3-fleet/bringup.env"
    settings.write_text('ROBOT_NAMESPACE=tb3_0\nTB3_BASE_SETUP=/custom/setup.bash\nLDS_MODEL=LDS-02\n')
    original = settings.read_bytes()
    subprocess.run(command, env=env, check=True, capture_output=True, timeout=10)
    assert settings.read_bytes() == original
    assert ("restart tb3-fleet-drive.service" in log.read_text()) == bringup_running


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
