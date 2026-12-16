"""Report the physical robot's name, ROS domain and routed IP at bringup."""

import argparse
import ipaddress
import json
import os
import socket
import time
from urllib.request import ProxyHandler
from urllib.request import Request
from urllib.request import build_opener


PING_URL = 'http://tb3.local:8000/robot_data'


def robot_ip():
    """Find the IPv4 source address the robot uses to reach the ping server."""
    destinations = socket.getaddrinfo(
        'tb3.local', 8000, socket.AF_INET, socket.SOCK_DGRAM,
    )
    for family, socktype, protocol, _, destination in destinations:
        with socket.socket(family, socktype, protocol) as connection:
            try:
                # UDP connect selects a route without sending any packets.
                connection.connect(destination)
                address = connection.getsockname()[0]
            except OSError:
                continue
        parsed = ipaddress.ip_address(address)
        if not (parsed.is_loopback or parsed.is_unspecified):
            return address
    raise OSError('No usable robot IPv4 route to tb3.local')


def post_robot_data(name, ros_domain_id):
    """POST the current address and supplied ROS domain as JSON."""
    payload = {
        'name': name,
        'ros_domain_id': ros_domain_id,
        'ip': robot_ip(),
    }
    request = Request(
        PING_URL,
        data=json.dumps(payload).encode('utf-8'),
        headers={'Content-Type': 'application/json'},
        method='POST',
    )
    # This is a local service; do not route it through an HTTP proxy.
    with build_opener(ProxyHandler({})).open(request, timeout=5) as response:
        if not 200 <= response.status < 300:
            raise OSError(f'Unexpected HTTP status {response.status}')
    print(f'Robot ping sent: {json.dumps(payload)}', flush=True)


def main(args=None):
    """Report once, with short retries if networking is not ready yet."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--name', default='blinky')
    parser.add_argument(
        '--ros-domain-id', type=int,
        default=os.environ.get('ROS_DOMAIN_ID') or None,
    )
    options = parser.parse_args(args)
    if options.ros_domain_id is None or options.ros_domain_id < 0:
        parser.error('Set ROS_DOMAIN_ID or provide --ros-domain-id')
    for attempt in range(3):
        try:
            post_robot_data(options.name, options.ros_domain_id)
            return 0
        except OSError as error:
            print(f'Robot ping attempt {attempt + 1}/3 failed: {error}',
                  flush=True)
            if attempt < 2:
                time.sleep(5)
    return 1


if __name__ == '__main__':
    raise SystemExit(main())
