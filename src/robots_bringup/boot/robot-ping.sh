#!/bin/sh
# Run on the robot: discover its address, then report it to the dashboard.
set -eu

send_ping() {
    payload=$(python3 - <<'PY'
import json
import os
import socket

domain = int(os.environ['ROS_DOMAIN_ID'])
if domain < 0:
    raise ValueError('ROS_DOMAIN_ID must be nonnegative')
with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as connection:
    # Select the source IP for the directory server without sending packets.
    connection.connect(('tb3.local', 8000))
    address = connection.getsockname()[0]
if address.startswith('127.') or address == '0.0.0.0':
    raise RuntimeError('No usable robot IPv4 route to tb3.local')
report = {
    'name': os.environ.get('ROBOT_NAME', 'blinky'),
    'ros_domain_id': domain,
    'ip': address,
}
if os.environ.get('ROBOT_HEARTBEAT') == 'true':
    report['heartbeat_interval'] = int(os.environ.get('ROBOT_HEARTBEAT_INTERVAL', '10'))
print(json.dumps(report))
PY
)

    curl --noproxy '*' --fail --show-error --silent \
        --connect-timeout 5 --max-time 10 \
        -X POST 'http://tb3.local:8000/robot_data' \
        -H 'Content-Type: application/json' \
        --data "$payload"
    printf '\nRobot boot POST sent: %s\n' "$payload"
}

send_ping
while [ "${ROBOT_HEARTBEAT:-false}" = true ]; do
    sleep "${ROBOT_HEARTBEAT_INTERVAL:-10}"
    send_ping
done
