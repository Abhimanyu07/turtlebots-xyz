"""Publish short-lived manual drive inputs in the enrolled robot namespace."""

from http.client import HTTPException, HTTPSConnection
import json
import os
from pathlib import Path
import signal
import ssl
import threading
import time
from urllib.parse import urlsplit
from uuid import uuid4

from geometry_msgs.msg import Twist
import rclpy
from rclpy.node import Node
from rclpy.signals import SignalHandlerOptions

VELOCITY = {
    'forward': (0.10, 0.0), 'reverse': (-0.10, 0.0),
    'left': (0.0, 0.6), 'right': (0.0, -0.6), 'stop': (0.0, 0.0),
}


class Drive(Node):
    def __init__(self):
        super().__init__('fleet_drive', namespace=os.environ['ROBOT_NAMESPACE'])
        self.publisher = self.create_publisher(Twist, 'cmd_vel', 1)
        self.input = ('stop', 0.0)
        self.moving = False
        self.done = threading.Event()
        self.create_timer(0.05, self.tick)
        threading.Thread(target=self.receive, daemon=True).start()

    def tick(self):
        direction, deadline = self.input
        if time.monotonic() >= deadline:
            direction = 'stop'
        if direction != 'stop' or self.moving:
            msg = Twist()
            msg.linear.x, msg.angular.z = VELOCITY[direction]
            self.publisher.publish(msg)
        self.moving = direction != 'stop'

    def receive(self):
        config = Path('/etc/tb3-fleet')
        pairing = json.loads((config / 'robot.json').read_text())
        url = urlsplit(pairing['url'])
        tls = ssl.create_default_context(cafile=str(config / 'tls.crt'))
        conn = HTTPSConnection(url.hostname, url.port, timeout=1, context=tls)
        headers = {'Authorization': 'Bearer ' + pairing['token']}
        receiver = uuid4().hex
        while not self.done.is_set():
            start = time.monotonic()
            try:
                path = f"/agent/{pairing['name']}/drive/{receiver}"
                conn.request('POST', path, headers=headers)
                response = conn.getresponse()
                body = response.read(2048)
                if response.status != 200:
                    raise ValueError(f'Fleet returned HTTP {response.status}')
                value = json.loads(body)
                direction = value['direction']
                if direction not in VELOCITY:
                    raise ValueError('Unknown direction')
                # Include network transit time in the local deadline.
                self.input = (direction, start + min(0.6, value['ttl']))
                pause = 0.08 if value['panel'] else 0.25
            except (OSError, ValueError, KeyError, HTTPException):
                self.input = ('stop', 0.0)
                conn.close()
                receiver = uuid4().hex
                pause = 0.5
            self.done.wait(pause)
        conn.close()


def main():
    rclpy.init(signal_handler_options=SignalHandlerOptions.NO)
    node = Drive()
    for sig in (signal.SIGINT, signal.SIGTERM):
        signal.signal(sig, lambda *_: node.done.set())
    try:
        while not node.done.is_set():
            rclpy.spin_once(node, timeout_sec=0.05)
    finally:
        node.done.set()
        if rclpy.ok():
            node.publisher.publish(Twist())
        node.destroy_node()
        rclpy.try_shutdown()


if __name__ == '__main__':
    main()
