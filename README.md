# turtlebots-xyz

[![Checks](https://github.com/Abhimanyu07/turtlebots-xyz/actions/workflows/checks.yml/badge.svg)](https://github.com/Abhimanyu07/turtlebots-xyz/actions/workflows/checks.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

Manage a TurtleBot3 fleet on ROS 2 Humble: try three robots in Gazebo, discover
physical robots on lab Wi-Fi, or use a local dashboard to start bringup, drive,
view logs, and deliver signed source releases.

This is an independent, early-stage project for supervised lab use. The ROS
package targets Humble on Ubuntu 22.04; the laptop dashboard also runs on macOS.
Physical movement and hardware-specific settings still need validation on each
robot. No cloud account is required to operate a fleet.

| I want to… | Start here |
| --- | --- |
| Try the project without hardware | [Run the simulation](#run-the-simulation) |
| Launch a physical robot and check its lidar | [Robot setup](src/robots_bringup/README.md) |
| Find and control robots from a laptop | [Start the dashboard](#start-the-dashboard) |
| Pair a robot, drive it, or release an update | [Fleet operation](docs/fleet.md) |
| Understand the components or troubleshoot | [Implementation guide](docs/architecture.md) |
| Report a bug or contribute | [Contributing](CONTRIBUTING.md) · [Support](SUPPORT.md) |

## Get the source

```bash
git clone https://github.com/Abhimanyu07/turtlebots-xyz.git
cd turtlebots-xyz
```

## Start the dashboard

On the laptop, connect to the robot Wi-Fi and use Python 3.10+ and OpenSSL 3+:

```bash
cd tb3_tools/tb3_ping
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python main.py
```

One command starts the directory at **http://tb3.local:8000/** and fleet controls
at **https://tb3.local:8443/**. The first start creates the fleet's credentials;
later starts reuse them. Log in to fleet controls as `fleet`, with the password
in `data/fleet/operator.password`, and trust `data/fleet/tls.crt` on the operator
computer. Keep the terminal running. See the [dashboard guide](tb3_tools/tb3_ping/README.md)
for certificate and network setup.

To add a robot, click **Add a robot** and copy the one-time pairing code. On that
robot, first [build the ROS workspace](src/robots_bringup/README.md#build-the-package),
then run from the repository root:

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 \
  --heartbeat true --interval 10 --namespace tb3_0
```

Paste the code when prompted. The installer saves credentials, selects the local
workspace, and sets up the fleet agent, bringup, and drive services. Configure the
robot's actual model and lidar as described in the [fleet guide](docs/fleet.md).
Use a unique name and namespace for each robot, such as `inky` and `tb3_1`.
Subsequent boots and installations reuse the pairing. Start bringup from the
fleet card, open **Control**, and hold W/S/A/D or an on-screen direction button
to drive. Releasing input or switching away from the browser stops manual drive.

Keep the laptop's full `tb3_tools/tb3_ping/data/fleet/` directory private and backed
up. It contains credentials and signing keys. The HTTP directory and ROS network
assume trusted local access; read the [security policy](SECURITY.md) before deployment.

## Run the simulation

Use an Ubuntu 22.04 workstation with ROS 2 Humble, colcon, initialized rosdep, and
a graphical session. Open Bash at the repository root:

```bash
source /opt/ros/humble/setup.bash
rosdep update
rosdep install --from-paths src --ignore-src --rosdistro humble -y
colcon build --packages-select robots_bringup --symlink-install
source install/setup.bash
export ROS_DOMAIN_ID=77
ros2 launch robots_bringup multi_robot_sim.launch.py
```

Gazebo opens with `tb3_0`, `tb3_1`, and `tb3_2`. In another sourced terminal at the
repository root, inspect the first robot:

```bash
source install/setup.bash
export ROS_DOMAIN_ID=77
ros2 topic echo /tb3_0/odom --once --field header
```

Press Ctrl+C in the launch terminal to stop simulation. See the
[ROS reference](docs/ros-bringup.md) for frames, lidar variants, and RViz.

## Development and community

Read [CONTRIBUTING.md](CONTRIBUTING.md) for setup, test commands, and pull requests.
The GitHub workflow runs portable checks on Python 3.10/3.12 and functional tests
in ROS 2 Humble. Hardware movement is verified separately. Changes are tracked in
[CHANGELOG.md](CHANGELOG.md); repository administration and releases are covered
in the [maintainer guide](docs/maintaining.md).

Please follow the [Code of Conduct](CODE_OF_CONDUCT.md). Report vulnerabilities
privately using [SECURITY.md](SECURITY.md). The maintainer is
[@Abhimanyu07](https://github.com/Abhimanyu07); private reports go to
**rosnect.dev@tutamail.com**.

## License

Original project code and documentation are available under the [MIT license](LICENSE).
Third-party software and policy text retain their own licenses and attribution;
see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
