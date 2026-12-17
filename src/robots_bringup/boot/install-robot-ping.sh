#!/bin/sh
# Install the boot check-in on the robot that runs this script.
set -eu

usage() {
    echo "Usage: sudo sh $0 ROBOT_NAME [ROS_DOMAIN_ID] [--heartbeat true|false] [--interval SECONDS] [--fleet PAIRING_DIR] [--namespace ROS_NAMESPACE] [--server HOST] [--directory-only]" >&2
    exit 2
}

[ "$#" -ge 1 ] || usage
name=$1
shift
domain=77
heartbeat=false
interval=10
pairing=
namespace=
server=tb3.local
directory_only=false
if [ "$#" -gt 0 ] && [ "${1#--}" = "$1" ]; then
    domain=$1
    shift
fi
while [ "$#" -gt 0 ]; do
    if [ "$1" = --directory-only ]; then
        directory_only=true
        shift
        continue
    fi
    [ "$#" -ge 2 ] || usage
    case "$1" in
        --heartbeat)
            case "$2" in
                true|false) heartbeat=$2 ;;
                *) usage ;;
            esac ;;
        --fleet) pairing=$2 ;;
        --namespace) namespace=$2 ;;
        --server) server=$2 ;;
        --interval)
            case "$2" in
                ''|0*|*[!0-9]*) usage ;;
                *) interval=$2 ;;
            esac ;;
        *) usage ;;
    esac
    shift 2
done
case "$name" in
    ''|[!a-z0-9]*|*[!a-z0-9_-]*)
        echo "Use a lowercase robot name starting with a letter or digit." >&2
        exit 2 ;;
esac
if [ "${#name}" -gt 40 ]; then
    echo "Robot names must be at most 40 characters." >&2
    exit 2
fi
case "$domain" in
    ''|*[!0-9]*) echo "ROS_DOMAIN_ID must be a nonnegative integer." >&2; exit 2 ;;
esac
if [ "$(id -u)" != 0 ]; then
    echo "Run the installer with sudo on the robot." >&2
    exit 1
fi
for command in python3 curl systemctl; do
    command -v "$command" >/dev/null || { echo "Missing command: $command" >&2; exit 1; }
done

boot_dir=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
if [ "$directory_only" = false ]; then
    for command in colcon openssl visudo sudo; do
        command -v "$command" >/dev/null || { echo "Missing command: $command" >&2; exit 1; }
    done
fi
# Reuse credentials on later installs; never silently replace a robot identity.
if [ "$directory_only" = false ] && [ -z "$pairing" ]; then
    if [ -f /etc/tb3-fleet/robot.json ]; then
        pairing=/etc/tb3-fleet
    else
        if [ -z "$namespace" ]; then
            namespace=$(printf 'robot_%s' "$name" | tr '-' '_')
        fi
        pairing=/etc/tb3-fleet
        python3 "$boot_dir/../../../tb3_tools/tb3_ping/robot/pair.py" \
            "$name" "$namespace" "$pairing" --server "$server"
    fi
fi
# The installer lives in this workspace; select its existing ROS installation.
workspace=$(CDPATH= cd -- "$boot_dir/../../.." && pwd)
if [ -z "${TB3_BASE_SETUP:-}" ] && [ -r "$workspace/install/setup.bash" ]; then
    TB3_BASE_SETUP=$workspace/install/setup.bash
    export TB3_BASE_SETUP
fi
install -D -m 755 "$boot_dir/robot-ping.sh" /usr/local/bin/robot-ping
install -m 644 "$boot_dir/robot-ping.service" /etc/systemd/system/robot-ping.service
config=$(mktemp /etc/robot-ping.env.XXXXXX)
trap 'rm -f "$config"' EXIT
printf 'ROBOT_NAME=%s\nROS_DOMAIN_ID=%s\nROBOT_HEARTBEAT=%s\nROBOT_HEARTBEAT_INTERVAL=%s\n' \
    "$name" "$domain" "$heartbeat" "$interval" > "$config"
chmod 644 "$config"
mv -f "$config" /etc/robot-ping.env

if [ "$directory_only" = false ]; then
    sh "$boot_dir/install-fleet.sh" "$pairing" "$name"
fi

systemctl daemon-reload
systemctl enable robot-ping.service
systemctl --no-block restart robot-ping.service
if [ "$directory_only" = false ]; then
    echo "Fleet controls installed. Open https://$server:8443/ to start or stop bringup."
fi
echo "Boot check-in enabled for $name (ROS domain $domain, heartbeat $heartbeat, interval ${interval}s)."
