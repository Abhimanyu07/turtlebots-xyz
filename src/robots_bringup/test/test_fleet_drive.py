"""Check the robot deadman with real Twist messages and an in-memory publisher."""

import importlib.util
from pathlib import Path
import time
from types import SimpleNamespace


def test_velocity_and_deadline():
    path = Path(__file__).parents[1] / 'boot' / 'fleet-drive.py'
    spec = importlib.util.spec_from_file_location('fleet_drive', path)
    drive = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(drive)
    messages = []
    node = SimpleNamespace(publisher=SimpleNamespace(publish=messages.append), moving=False)
    for direction, expected in drive.VELOCITY.items():
        node.input = (direction, time.monotonic() + 1)
        drive.Drive.tick(node)
        assert (messages[-1].linear.x, messages[-1].angular.z) == expected
    node.input = ('forward', time.monotonic() + 1)
    drive.Drive.tick(node)
    drive.Drive.tick(node)
    assert messages[-2].linear.x == messages[-1].linear.x == 0.1
    node.input = ('forward', time.monotonic() - 1)
    drive.Drive.tick(node)
    assert (messages[-1].linear.x, messages[-1].angular.z) == (0.0, 0.0)
    count = len(messages)
    drive.Drive.tick(node)
    assert len(messages) == count  # Idle receiver leaves cmd_vel available.
