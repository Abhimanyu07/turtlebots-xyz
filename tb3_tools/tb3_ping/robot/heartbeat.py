#!/usr/bin/env python3
"""Run alongside robot bringup: python3 heartbeat.py --name timmy."""

import argparse
import json
import os
import time
from urllib.request import ProxyHandler, Request, build_opener

HEARTBEAT_INTERVAL = 10


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--name", required=True, help="Unique robot name, e.g. timmy or shark")
    parser.add_argument("--ros-domain-id", type=int, default=os.getenv("ROS_DOMAIN_ID", "0"),
                        help="Robot ROS domain ID (defaults to ROS_DOMAIN_ID, or 0)")
    args = parser.parse_args()
    body = json.dumps({"name": args.name, "ros_domain_id": args.ros_domain_id}).encode()
    # Connect directly to the laptop, even if HTTP proxy variables are set.
    opener = build_opener(ProxyHandler({}))
    while True:
        request = Request(
            "http://tb3.local:8000/robot_data",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            # Resolve the hostname on each request; the server records our source IP.
            with opener.open(request, timeout=5):
                pass
        except OSError as error:
            print(f"Directory unavailable: {error}. Retrying in {HEARTBEAT_INTERVAL}s.", flush=True)
        time.sleep(HEARTBEAT_INTERVAL)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
