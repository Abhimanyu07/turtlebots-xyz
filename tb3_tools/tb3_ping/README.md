# TurtleBot directory and fleet dashboard

Run the dashboard on the robot Wi-Fi. One command starts the **directory**, which shows addresses and heartbeats, and **fleet controls**, which start and stop bringup and manage releases.

## Start the laptop dashboard

From the repository root on the laptop, using Python 3.10 or later:

```bash
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

Open **http://tb3.local:8000/** on the lab network or **http://localhost:8000/** on the laptop, then follow **Fleet controls** to **https://tb3.local:8443/**. Leave the terminal running so it advertises `tb3.local` and serves both dashboards.

The first start creates the fleet's credentials automatically; later starts reuse them. Log in as `fleet`, with the password in `data/fleet/operator.password`. Trust `data/fleet/tls.crt` on the operator computer. Certificate generation requires OpenSSL 3 or later.

## Install on a robot

In Fleet controls, click **Add a robot** and copy the one-time pairing code. On the robot, from its repository root:

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 \
  --heartbeat true --interval 10
```

Paste the code when prompted. The installer enrolls the robot, downloads its credentials, selects this workspace's `install/setup.bash` if built, and installs the fleet services. No `init`, `enroll`, SCP, or manual workspace-path editing is needed. A code expires after 15 minutes and is restricted to the first robot that uses it. Its certificate fingerprint authenticates the dashboard before any secret is sent.

If the robot was already enrolled manually but its fleet agent has never connected, a new code completes that installation using the existing credentials. Pass its enrolled namespace, e.g. `--namespace tb3_0`. Once the fleet agent has connected, fresh codes cannot retrieve that robot's pairing; later installations reuse the pairing saved on the robot.

The default namespace is `robot_blinky`; use `--namespace tb3_0` to keep an existing ROS namespace. Later installs reuse `/etc/tb3-fleet/` and preserve `/etc/tb3-fleet/bringup.env`. Keep any hardware settings such as `TURTLEBOT3_MODEL` and `LDS_MODEL` there; initial values are copied from the installer's environment when present. Stop any previous bringup launcher before using **Start bringup**. The installer leaves bringup stopped until requested.

Use `--directory-only` for the earlier heartbeat-only installation. Manual pairing with `--fleet PAIRING_DIR` remains supported. The robot needs Python 3, ROS 2 Humble, colcon, curl, sudo, OpenSSL and systemd. The laptop must be reachable at `tb3.local` on ports 8000 and 8443.

Once the agent checks in, use **Start bringup** or **Stop bringup** in Fleet controls. **Control** becomes available when the drive receiver checks in. Hold W/S to move or A/D to rotate. Release the key or press Space to stop.

The installer runs the ROS drive receiver as the same user as bringup, with supplementary membership in `tb3-fleet` to read its credential. This avoids Fast DDS shared-memory delivery problems between different local Unix users. The fleet agent continues to run as `tb3-fleet`. Reinstalling while bringup is running restarts the drive receiver to apply service changes.

[Pairing, publishing, rollback, and drive setup](../../docs/fleet.md) · [Heartbeat protocol and Wi-Fi troubleshooting](../../docs/robot-directory.md)
