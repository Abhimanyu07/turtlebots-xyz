"""Exercise the boot shell script without sending requests to a real robot."""

import json
import os
from pathlib import Path
import subprocess
import sys

import pytest


@pytest.mark.parametrize(('curl_status', 'heartbeat', 'interval'), [
    (0, False, None), (22, False, None), (0, True, None), (0, True, 20),
])
def test_boot_post_payload_and_exit_status(tmp_path, curl_status, heartbeat, interval):
    """Build the routed-IP JSON and propagate HTTP failures to systemd."""
    (tmp_path / 'socket.py').write_text(
        'AF_INET = 2\nSOCK_DGRAM = 2\n'
        'class socket:\n'
        '    def __init__(self, *args): pass\n'
        '    def __enter__(self): return self\n'
        '    def __exit__(self, *args): pass\n'
        '    def connect(self, destination):\n'
        '        assert destination == ("tb3.local", 8000)\n'
        '    def getsockname(self): return ("192.168.1.73", 12345)\n',
    )
    recorded = tmp_path / 'curl-args.json'
    curl = tmp_path / 'curl'
    curl.write_text(
        f'#!{sys.executable}\n'
        'import json, os, sys\n'
        'from pathlib import Path\n'
        'Path(os.environ["PING_TEST_ARGS"]).write_text('
        'json.dumps(sys.argv[1:]))\n'
        f'sys.exit({curl_status})\n',
    )
    curl.chmod(0o755)
    environment = dict(
        os.environ,
        PATH=f'{tmp_path}:{os.environ["PATH"]}',
        PYTHONPATH=str(tmp_path),
        ROS_DOMAIN_ID='77',
        ROBOT_NAME='blinky',
        PING_TEST_ARGS=str(recorded),
        PYTHONDONTWRITEBYTECODE='1',
    )
    environment['ROBOT_HEARTBEAT'] = 'true' if heartbeat else 'false'
    environment.pop('ROBOT_HEARTBEAT_INTERVAL', None)
    if interval is not None:
        environment['ROBOT_HEARTBEAT_INTERVAL'] = str(interval)
    # Allow one immediate repeat, then stop the heartbeat loop.
    pause = tmp_path / 'sleep'
    pause.write_text(
        '#!/bin/sh\n'
        'echo "$1" >> "$PING_TEST_ARGS.sleeps"\n'
        '[ "$(wc -l < "$PING_TEST_ARGS.sleeps")" -lt 2 ]\n'
    )
    pause.chmod(0o755)
    script = Path(__file__).parents[1] / 'boot' / 'robot-ping.sh'
    result = subprocess.run(
        ['sh', str(script)], env=environment, capture_output=True, text=True, timeout=5,
    )
    assert result.returncode == (1 if heartbeat else curl_status)
    arguments = json.loads(recorded.read_text())
    assert 'http://tb3.local:8000/robot_data' in arguments
    assert 'Content-Type: application/json' in arguments
    expected = {
        'name': 'blinky', 'ros_domain_id': 77, 'ip': '192.168.1.73',
    }
    if heartbeat:
        expected['heartbeat_interval'] = interval or 10
        assert (tmp_path / 'curl-args.json.sleeps').read_text().splitlines() == [
            str(interval or 10), str(interval or 10),
        ]
        assert result.stdout.count('Robot boot POST sent') == 2
    assert json.loads(arguments[arguments.index('--data') + 1]) == expected
    assert ('Robot boot POST sent' in result.stdout) == (curl_status == 0)
