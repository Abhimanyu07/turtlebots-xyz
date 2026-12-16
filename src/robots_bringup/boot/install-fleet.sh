#!/bin/sh
# Called by the boot installer when a robot pairing is supplied.
set -eu
pairing=$1
robot=$2
boot_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
user=${TB3_BRINGUP_USER:-${SUDO_USER:-}}
if [ -z "$user" ] || [ "$user" = root ] || ! id "$user" >/dev/null; then
    echo "Install with sudo from the robot's non-root ROS account." >&2
    exit 1
fi
case "$user" in *[!a-zA-Z0-9_-]*) exit 2 ;; esac
for cmd in colcon openssl visudo sudo; do
    command -v "$cmd" >/dev/null || { echo "Missing command: $cmd" >&2; exit 1; }
done
namespace=$(python3 - "$pairing/robot.json" "$robot" <<'PY'
import json, re, sys
from urllib.parse import urlsplit
with open(sys.argv[1]) as f:
    cfg = json.load(f)
url = urlsplit(cfg["url"])
if (cfg["name"] != sys.argv[2] or url.scheme != "https" or not url.hostname
        or not re.fullmatch(r"[a-zA-Z_][a-zA-Z_0-9]*", cfg["namespace"])):
    sys.exit("Pairing does not match the robot name or contains invalid settings")
print(cfg["namespace"])
PY
)
openssl x509 -in "$pairing/tls.crt" -noout
openssl pkey -pubin -in "$pairing/release.pub" -noout
if ! id tb3-fleet >/dev/null 2>&1; then
    useradd --system --user-group --home-dir /var/lib/tb3-fleet --shell /usr/sbin/nologin tb3-fleet
fi
install -d -m 755 -o tb3-fleet -g tb3-fleet /var/lib/tb3-fleet
install -d -m 755 /etc/tb3-fleet /usr/local/lib/tb3-fleet
install -m 640 -o root -g tb3-fleet "$pairing/robot.json" /etc/tb3-fleet/robot.json
install -m 644 "$pairing/tls.crt" "$pairing/release.pub" /etc/tb3-fleet/
install -m 755 "$boot_dir/fleet-ros.sh" /usr/local/lib/tb3-fleet/
install -m 644 "$boot_dir/fleet-agent.py" "$boot_dir/fleet-drive.py" /usr/local/lib/tb3-fleet/
if [ ! -f /etc/tb3-fleet/bringup.env ]; then
    printf 'ROBOT_NAMESPACE=%s\nTB3_BASE_SETUP=/opt/ros/humble/setup.bash\n' "$namespace" > /etc/tb3-fleet/bringup.env
fi
install -d -m 755 /etc/systemd/system/robot-bringup.service.d
printf '[Service]\nUser=%s\n' "$user" > /etc/systemd/system/robot-bringup.service.d/user.conf
rule=$(mktemp)
trap 'rm -f "$rule"' EXIT
printf '%s\n' 'tb3-fleet ALL=(root) NOPASSWD: /usr/bin/systemctl start robot-bringup.service, /usr/bin/systemctl stop robot-bringup.service' > "$rule"
visudo -cf "$rule"
install -m 440 "$rule" /etc/sudoers.d/tb3-fleet
install -m 644 "$boot_dir/robot-bringup.service" "$boot_dir/tb3-fleet-agent.service" "$boot_dir/tb3-fleet-drive.service" /etc/systemd/system/
systemctl daemon-reload
systemctl enable tb3-fleet-agent.service
systemctl restart tb3-fleet-agent.service
