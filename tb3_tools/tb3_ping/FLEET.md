# Fleet bringup and OTA releases

The laptop stores robot assignments and serves the operator dashboard over HTTPS on
port 8443. Each enrolled robot polls it every two seconds over an outbound
connection. Start and Stop operate the robot's systemd bringup unit. The original
HTTP directory on port 8000 continues to accept check-ins from older robots.

## Set up the laptop once

Use Ubuntu with Python 3.10+ and OpenSSL 3. From the repository root:

```bash
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python fleet.py init --host tb3.local
python fleet.py enroll blinky --namespace tb3_0
python fleet.py serve
```

Open **https://tb3.local:8443/** and log in as `fleet` using the generated password
in `data/fleet/operator.password`. Import the generated `data/fleet/tls.crt` as a
trusted certificate on the operator computer. Keep the existing directory
(`python main.py` in another terminal) running to advertise `tb3.local`, or choose
the laptop's existing DNS hostname or stable IPv4 address at initialization. Allow TCP 8443
on the robot network. Keep the laptop and robot clocks synchronized.

Enroll each additional robot with its own name and ROS namespace. Copy **only that
robot's pairing directory**, e.g. `data/fleet/pairings/blinky/`, to the robot over
SSH or USB. It contains a robot-specific credential and the public keys used to
verify the server and releases. Keep the laptop's `data/fleet/` private and backed
up. It contains the signing key, TLS key, password, assignments and releases.
Set `TB3_FLEET_DATA` to an absolute path to use a different data directory.

## Install on each robot once

On a ROS 2 Humble robot with Python 3, colcon, curl, sudo, OpenSSL 3 and systemd,
run from the repository root as the normal ROS account using sudo. In this example
the pairing was copied to `~/blinky/`.

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 --heartbeat true --fleet "$HOME/blinky"
```

The agent starts immediately and at each boot. Bringup starts on operator request.
The existing `--heartbeat` and `--interval` flags still control the port 8000
directory check-in. Fleet state on port 8443 uses the agent's own poll.

Set `TB3_BASE_SETUP` in `/etc/tb3-fleet/bringup.env` to the absolute path of the
robot's existing ROS workspace `install/setup.bash` to launch it as the **local**
release. The default `/opt/ros/humble/setup.bash` also supports staging a first
release containing `robots_bringup` on a robot with its dependencies installed.
Both the ROS account and the `tb3-fleet` service user need read and directory
traversal access to the chosen underlay. Put local settings such as
`TURTLEBOT3_MODEL=burger` and `LDS_MODEL=LDS-02` in the same file. The installer
sets the namespace from enrollment and preserves this file on subsequent runs.
After editing it, restart `tb3-fleet-agent.service` and use Stop/Start on the card
to apply changes to bringup. Switch off any previous automatic bringup launcher
before giving this service ownership of hardware.

## Publish and roll out

From `tb3_tools/tb3_ping` on the laptop, publish the workspace source directory.
Run the command again with a fresh version when the code changes.

```bash
python fleet.py publish v1 --src ../../src
```

For a camera release, include its ROS package and launch integration in the source
tree. Optionally require specific system packages and a first message on a topic:

```bash
python fleet.py publish camera-v2 --src ../../src \
  --require-deb v4l-utils --health-topic camera/image_raw
```

The topic is relative to each robot's namespace. The repeated `--require-deb`
option checks installed packages before building. Kernel drivers, device permissions
and new OS packages require provisioning on the robot. ROS packages shipped in
the release build together in a fresh overlay.

1. Choose a version on one robot's card and click **Assign**. Offline robots retain
   their assignments across laptop restarts. On reconnect the agent verifies the
   signature and archive digest, checks declared dependencies, builds with colcon,
   and reports readiness. Staging leaves running bringup alone.
2. Click **Stop bringup** if it is running, then **Start bringup** when the assigned
   release is ready. The card reports the systemd state and startup result. With
   a health topic the agent waits up to 30 seconds for a message. Without one it
   checks that the launch process stays up for five seconds.
3. Click **View logs** for the most recent journal lines. Build errors appear on
   the card. The complete build log is on the robot under
   `/var/lib/tb3-fleet/releases/<version>/build.log`.
4. Assign the verified version to the other robots. To roll back, assign an older
   published version or **local**, stop, and start again. On a failed startup
   check, the agent restores the previous release selection on disk and leaves
   bringup stopped. Assign the previous version on the card before starting it.

Start and Stop requests expire after 20 seconds. An offline robot cannot receive
a new start request. A release assignment persists until replaced. Updates change
the ROS overlay; agent and operating system upgrades use their own installation
procedures. Robot credentials can be disabled by removing that enrollment from
the fleet database while the server is stopped. Keep retained release directories
for rollback; builds consume disk space on each robot.

## Drive from a robot card

With bringup running, click **Control** on the robot's card. Hold **W** to drive
forward, **S** to reverse, **A** to rotate left, or **D** to rotate right. The
on-screen buttons also support press-and-hold. Release the input or press
**Space** to stop. Closing the panel or switching windows ends the session.
Only one panel can drive a robot at a time.

The Humble receiver publishes `geometry_msgs/msg/Twist` to the robot's
namespaced `cmd_vel` topic at 0.10 m/s or 0.6 rad/s. Input expires after
0.6 seconds without renewal. Manual control assumes other velocity sources,
such as navigation, are idle. Space stops the manual drive command.

For an existing fleet, restart the updated dashboard and rerun the fleet
installer on each robot using its existing pairing. Stop and start bringup
once to load the companion drive receiver.
