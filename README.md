# turtlebots-xyz

Run a fleet of TurtleBot3 robots on ROS 2 Humble. You can try three robots in Gazebo, find physical robots on lab Wi-Fi, or use the laptop dashboard to start bringup, drive a robot, view logs, and roll out software updates.

| I want to… | Start here |
| --- | --- |
| Try the project without hardware | Run the simulation below |
| Launch a physical robot and check its lidar | [Robot setup](src/robots_bringup/README.md) |
| See robot names, IPs, and online status | [Laptop dashboard](tb3_tools/tb3_ping/README.md) |
| Pair a robot, drive it, or release an update | [Fleet setup and operation](docs/fleet.md) |
| Understand the code or diagnose a problem | [Implementation guide](docs/architecture.md) |

## Run the simulation

Use an Ubuntu workstation with ROS 2 Humble, colcon, rosdep, and a graphical session. Open Bash **at the root of this checkout**, where the `src/` directory lives. With rosdep initialized, install the package dependencies and launch Gazebo:

```bash
source /opt/ros/humble/setup.bash
rosdep update
rosdep install --from-paths src --ignore-src --rosdistro humble -y
colcon build --packages-select robots_bringup --symlink-install
source install/setup.bash
export ROS_DOMAIN_ID=77
ros2 launch robots_bringup multi_robot_sim.launch.py
```

Gazebo opens with `tb3_0`, `tb3_1`, and `tb3_2`. To check the first robot, open another terminal at the repository root:

```bash
source install/setup.bash
export ROS_DOMAIN_ID=77
ros2 topic echo /tb3_0/odom --once --field header
```

Press Ctrl+C in the launch terminal to stop the simulation.

## Use physical robots

On the **laptop**, start the directory on port 8000. On **each robot**, install the boot heartbeat with a unique name. The robot then appears in the directory after connecting to Wi-Fi. For dashboard control, also start the HTTPS fleet server on port 8443, enroll each robot, and install its pairing. The fleet card provides **Start bringup**, **Stop bringup**, **Control**, and **View logs**. [Laptop and heartbeat commands](tb3_tools/tb3_ping/README.md) · [Pairing and first launch](docs/fleet.md)
