"""Tests for robot IP selection and the directory POST payload."""

from unittest.mock import MagicMock
from unittest.mock import patch
import json
import socket
from urllib.error import HTTPError

import pytest

from robots_bringup import robot_ping


def test_ip_uses_route_to_directory():
    """Select the source address for the actual server, not another NIC."""
    destination = ('192.168.1.10', 8000)
    connection = MagicMock()
    connection.getsockname.return_value = ('192.168.1.73', 45678)
    with patch.object(socket, 'getaddrinfo', return_value=[
        (socket.AF_INET, socket.SOCK_DGRAM, 17, '', destination),
    ]) as resolve, patch.object(socket, 'socket') as create:
        create.return_value.__enter__.return_value = connection
        assert robot_ping.robot_ip() == '192.168.1.73'
    resolve.assert_called_once_with(
        'tb3.local', 8000, socket.AF_INET, socket.SOCK_DGRAM,
    )
    connection.connect.assert_called_once_with(destination)
    connection.send.assert_not_called()


def test_post_payload():
    """Send the requested field names with an integer ROS domain ID."""
    with patch.object(robot_ping, 'robot_ip', return_value='192.168.1.73'), \
            patch.object(robot_ping, 'build_opener') as create:
        opener = create.return_value
        opener.open.return_value.__enter__.return_value.status = 200
        robot_ping.post_robot_data('blinky', 88)
    request = opener.open.call_args.args[0]
    assert request.full_url == 'http://tb3.local:8000/robot_data'
    assert request.method == 'POST'
    assert request.get_header('Content-type') == 'application/json'
    assert json.loads(request.data) == {
        'name': 'blinky', 'ros_domain_id': 88, 'ip': '192.168.1.73',
    }
    assert opener.open.call_args.kwargs['timeout'] == 5


def test_domain_environment_and_explicit_override(monkeypatch):
    """Use the exported domain unless the caller explicitly supplies one."""
    monkeypatch.setenv('ROS_DOMAIN_ID', '42')
    with patch.object(robot_ping, 'post_robot_data') as post:
        assert robot_ping.main([]) == 0
        post.assert_called_once_with('blinky', 42)
        post.reset_mock()
        assert robot_ping.main(['--ros-domain-id', '77']) == 0
        post.assert_called_once_with('blinky', 77)


def test_missing_domain_does_not_report_a_guess(monkeypatch):
    """Require a known ROS domain for standalone invocations."""
    monkeypatch.delenv('ROS_DOMAIN_ID', raising=False)
    with pytest.raises(SystemExit) as error:
        robot_ping.main([])
    assert error.value.code == 2


def test_retries_network_failure_then_exits():
    """Retry startup networking and stop once the POST succeeds."""
    with patch.object(robot_ping, 'post_robot_data', side_effect=[
        OSError('No route'), None,
    ]) as post, patch.object(robot_ping.time, 'sleep') as sleep:
        assert robot_ping.main(['--ros-domain-id', '77']) == 0
    assert post.call_count == 2
    sleep.assert_called_once_with(5)


def test_stops_after_three_failed_attempts():
    """Do not keep retrying indefinitely if the directory is unavailable."""
    failure = HTTPError(robot_ping.PING_URL, 503, 'Unavailable', {}, None)
    with patch.object(robot_ping, 'post_robot_data', side_effect=failure) \
            as post, patch.object(robot_ping.time, 'sleep'):
        assert robot_ping.main(['--ros-domain-id', '77']) == 1
    assert post.call_count == 3
