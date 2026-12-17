# Fleet bringup and OTA releases

The laptop stores robot assignments and serves the operator dashboard over HTTPS on
port 8443. Each enrolled robot polls it every two seconds over an outbound
connection. Start and Stop operate the robot's systemd bringup unit. The original
HTTP directory on port 8000 continues to accept check-ins from older robots.

## Start the laptop

Use Python 3.10+ and OpenSSL 3 or later on the laptop, on the robot Wi-Fi.
From the repository root:

```bash
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

This starts the HTTP directory on port 8000, advertises `tb3.local`, and starts
fleet controls over HTTPS on port 8443. Fleet keys and the database are created
on the first start and reused thereafter. Stop both services with Ctrl+C.

Open **https://tb3.local:8443/** and log in as `fleet` using the generated password
in `data/fleet/operator.password`. Import `data/fleet/tls.crt` as a trusted
certificate on the operator computer. Keep `data/fleet/` private and backed up;
it contains the fleet's credentials and signing keys. `TB3_FLEET_DATA` can select
another absolute data directory. Allow TCP 8000 and 8443 between laptop and robots,
and keep their clocks synchronized.

## Install on each robot once

In Fleet controls, click **Add a robot** and copy the pairing code. On a ROS 2
Humble robot with Python 3, colcon, curl, sudo, OpenSSL and systemd, run from its
repository root as the normal ROS account using sudo:

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 \
  --heartbeat true --interval 10
```

Paste the code at the prompt. It pins the dashboard's certificate before the
installer transmits its secret over HTTPS. Codes expire in 15 minutes and can
only provision the first robot name and namespace that claim them. A failed
response can be retried with the same code. Existing robot credentials cannot
be replaced by claiming another code.

The installer downloads and saves the pairing, selects the workspace's existing
`install/setup.bash` if present, and installs the fleet agent and bringup services.
There is no manual `init`, `enroll`, SCP or workspace-path editing for this flow.
The default namespace is `robot_blinky`; add `--namespace tb3_0` to use an existing
namespace. Each robot must have its own namespace. `--server HOST` selects a
different dashboard hostname for pairing.

Later installations reuse `/etc/tb3-fleet/robot.json` without prompting and
preserve `/etc/tb3-fleet/bringup.env`. Set any hardware-specific values such as
`TURTLEBOT3_MODEL=burger` and `LDS_MODEL=LDS-02` in that file. On first install,
these values are copied from the installer's environment when available, e.g.
`sudo env TURTLEBOT3_MODEL=burger LDS_MODEL=LDS-02 sh ...`.
Without a built workspace the underlay defaults to `/opt/ros/humble/setup.bash`;
stage a release containing `robots_bringup`, or set `TB3_BASE_SETUP` to a built
workspace. Both the ROS account and `tb3-fleet` need read and directory traversal
access to the selected workspace.

The agent starts immediately and at each boot. Bringup starts only when requested
from the dashboard. Stop any previous bringup launcher before giving the fleet
service ownership of the hardware. After changing bringup settings, restart
`tb3-fleet-agent.service` and use Stop/Start on the card.

`--directory-only` installs just the heartbeat without pairing. The existing
`--heartbeat` and `--interval` options control directory check-ins on port 8000;
the fleet agent polls port 8443 independently.

### Manual pairing for offline provisioning

The existing commands remain available:

```bash
python fleet.py enroll blinky --namespace tb3_0
```

Copy only `data/fleet/pairings/blinky/` to `~/blinky/` on that robot, then install
with `--fleet "$HOME/blinky"`. An existing fleet can also be started separately
with `python fleet.py serve`; do not run it alongside `python main.py`, which now
starts both listeners. `python fleet.py init --host HOST` still supports explicit
initialization before the first combined startup.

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
