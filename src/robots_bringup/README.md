# robots_bringup

This ROS 2 Humble package launches TurtleBot3 hardware or a three-robot Gazebo simulation. Each robot has its own topic namespace and TF frame names. Run these commands in Bash from the **repository root** on the machine that will run the launch file.

## Build the package

With ROS 2 Humble, colcon, and initialized rosdep installed:

```bash
source /opt/ros/humble/setup.bash
rosdep update
rosdep install --from-paths src --ignore-src --rosdistro humble -y
colcon build --packages-select robots_bringup --symlink-install
source install/setup.bash
export ROS_DOMAIN_ID=77
```

Source the workspace and export the domain again in each new ROS terminal.

## Choose a launch

**Simulation on a workstation** starts three robots with distinct starting poses:

```bash
ros2 launch robots_bringup multi_robot_sim.launch.py
```

**Physical hardware on a robot** starts the base, lidar, and robot description. Replace the example model and lidar with the ones fitted to your robot. Give each robot a unique namespace and dashboard name. Use this manual launch when the fleet bringup service is stopped.

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py \
  namespace:=tb3_0 robot_name:=blinky model:=burger lds_model:=LDS-02
```

In a second sourced terminal on domain 77, inspect the scan and its transform:

```bash
ros2 topic echo /tb3_0/scan --once --field header --qos-reliability best_effort
ros2 run tf2_ros tf2_echo tb3_0/odom tb3_0/base_scan
```

The scan frame should be `tb3_0/base_scan`. Ctrl+C stops the foreground launch. Append `--show-args` to a launch command to inspect its available settings.

## Check in at boot

Run once on the physical robot, with `python main.py` running on the laptop on the
same Wi-Fi. In the laptop's **Fleet controls** page, click **Add a robot** and copy
the pairing code. The installer prompts for it, downloads the robot's credentials,
and installs both the heartbeat and fleet controls:

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 --heartbeat true --interval 10
journalctl -b -u robot-ping.service -n 20 --no-pager
```

The installer detects this workspace's `install/setup.bash`. The default namespace
is `robot_blinky`; add `--namespace tb3_0` to preserve an existing namespace. Later
installs reuse the saved pairing and bringup settings. Use `--directory-only` to
install just the heartbeat without a pairing prompt.

Use `--heartbeat false` for one successful report per boot. With the service installed, add `send_ping:=false` to a manual hardware launch to avoid a second check-in.

[Frames, lidar variants, shared-world poses, and RViz](../../docs/ros-bringup.md) · [Fleet-managed launch and keyboard drive](../../docs/fleet.md)
