# robots_bringup

Launch files and bringup helpers for the multi-robot TurtleBot3 project.

This package owns robot identity at launch time. Each robot should run with a
stable namespace such as `tb3_0`, `tb3_1`, or `tb3_2`. The launch files also
prefix ROS-facing TF frame IDs so frames do not collide between identical
robots.

## Single Robot

Use this on a physical TurtleBot3 or for one robot identity:

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py namespace:=tb3_0
```

Both launch files force `ROS_DOMAIN_ID=77` by default for the ROS nodes they
start. Override it only when the whole multi-robot system intentionally uses a
different domain:

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py namespace:=tb3_0 ros_domain_id:=88
```

Physical robot bringup also sends one JSON POST to
`http://tb3.local:8000/robot_data`, with:

- `name`: `blinky` by default; override with `robot_name:=...`.
- `ros_domain_id`: the `ROS_DOMAIN_ID` exported in the terminal that started
  the launch. The ping preserves this value independently of the launch's
  `ros_domain_id` setting for ROS nodes. There is no fallback domain for ping;
  if the terminal variable is unset or empty, the ping exits with an error.
- `ip`: the robot's current IPv4 source address for the route to `tb3.local`.
  It is discovered on the robot, not hardcoded or taken from an arbitrary
  interface. The robot must be able to resolve `tb3.local`.

The POST runs in a separate process, retries up to three times on network
failure, then exits. It does not block ROS startup and does not run in the
simulation launch. Rebuild and source the workspace after updating:

```bash
colcon build --packages-select robots_bringup --symlink-install
source install/setup.bash
ros2 launch robots_bringup turtlebot3_robot.launch.py robot_name:=blinky
```

To send it manually on the robot using the terminal's existing export:

```bash
echo "$ROS_DOMAIN_ID"
ros2 run robots_bringup robot_ping --name blinky
```

When `--ros-domain-id` is omitted, the helper reads `ROS_DOMAIN_ID` from its
environment and fails explicitly if it is unset. A standalone shell may have
a different domain from the one set inside a launch.

The installed curl script also reads the calling shell's exported variable:

```bash
/usr/local/bin/robot-ping
```

No configuration file is read by that script itself. The systemd boot service
loads `/etc/robot-ping.env` because it has no terminal environment to inherit.

The same identity can also be provided by environment variable:

```bash
export ROBOT_NAMESPACE=tb3_0
ros2 launch robots_bringup turtlebot3_robot.launch.py
```

Expected topic and frame pattern:

```text
/tb3_0/cmd_vel
/tb3_0/scan
/tb3_0/odom
tb3_0/odom -> tb3_0/base_footprint -> tb3_0/base_link
```

TF frame IDs are prefixed per robot, but TF transport stays on the standard
`/tf` and `/tf_static` topics. That lets RViz and manager nodes see one
combined TF tree.

## Physical multi-robot TF and RViz

The physical launch now follows the working simulation's frame convention:

```text
world                                      (optional measured reference)
  -> tb3_0/odom -> tb3_0/base_footprint -> tb3_0/base_link -> tb3_0/base_scan
  -> tb3_1/odom -> tb3_1/base_footprint -> tb3_1/base_link -> tb3_1/base_scan
  -> tb3_2/odom -> tb3_2/base_footprint -> tb3_2/base_link -> tb3_2/base_scan
```

Each robot publishes its own `/tb3_N/scan`, `/tb3_N/odom`, and
`/tb3_N/robot_description`. Transforms are shared on `/tf` and `/tf_static`.
Keep all robots and the RViz workstation on the same ROS domain. Physical
bringup uses `use_sim_time:=false`; synchronize the robot/workstation system
clocks when running across machines.

Hardware-specific changes:

- LDS-01 receives its complete namespaced `frame_id` as a node parameter.
- LDS-02 also receives the complete frame; its internal `namespace` parameter
  is empty to prevent an extra prefix. The node/topic namespace is still
  applied by the parent group.
- LDS-03 loads its vendor YAML, then overrides `frame_id`, `topic_name` and
  port directly. Its vendor launch did not consume our `frame_id` argument.
- Humble's odometry node receives `odometry.frame_id=odom` and
  `odometry.child_frame_id=base_footprint`. The TurtleBot3 driver adds the
  configured namespace once. `diff_drive_controller.odometry.*` was not the
  parameter name that node reads.

`lds_model` still defaults from `LDS_MODEL`, falling back to `LDS-01`.
Set it to match the fitted lidar. Empty `lidar_port` uses `/dev/ttyUSB0` for
LDS-01 and `/dev/tb3_lidar` for LDS-03; override it for your wiring. The Humble
LDS-02 driver auto-detects its USB device and does not accept a port override.

### Shared world view, like the simulation

Gazebo supplies known starting poses. For physical robots, supply the measured
initial pose of each robot's odometry origin yourself. The optional
`publish_world_to_odom_tf` defaults to `false` and requires `world_pose` when
enabled. Position units are metres and yaw is radians.

On the first robot, if its odometry origin defines your world origin:

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py \
  namespace:=tb3_0 ros_domain_id:=77 send_ping:=false \
  publish_world_to_odom_tf:=true world_pose:="0,0,0"
```

On a second robot, **only if its initial odometry origin is one metre along
world X with the same heading**:

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py \
  namespace:=tb3_1 ros_domain_id:=77 send_ping:=false \
  publish_world_to_odom_tf:=true world_pose:="1,0,0"
```

Use `tb3_2` and its measured pose for a third robot. Measure again if the robot
starts at a different pose or its odometry is reset. This static reference
allows a shared bringup view, but does not correct odometry drift or perform
map merging. Keep it disabled when SLAM/localization publishes a parent of
the same odometry frame: each child TF frame must have one parent/owner.

After rebuilding and sourcing this package on the workstation, open the new
physical-robot RViz configuration:

```bash
export ROS_DOMAIN_ID=77
rviz2 -d "$(ros2 pkg prefix robots_bringup)/share/robots_bringup/rviz_configs/multi_robot_real_bringup.rviz" \
  --ros-args -p use_sim_time:=false
```

It retains the simulation's shared `world` view and adds three namespaced
RobotModel descriptions plus colored scans using Best Effort/Volatile QoS.
The tested simulation launch and its original RViz configuration are unchanged.
Without the optional world transforms, use a robot's `tb3_N/odom` as the fixed
frame for that robot; a shared map view needs the real mapping transforms.

Check the first robot's published header and complete transform chain:

```bash
ros2 topic echo /tb3_0/scan --once --field header --qos-reliability best_effort
ros2 run tf2_ros tf2_echo tb3_0/odom tb3_0/base_scan
# Only when world-to-odom is enabled:
ros2 run tf2_ros tf2_echo world tb3_0/base_scan
```

The scan header must say `tb3_0/base_scan`. If it still says `base_scan`, make
sure the old bringup process was stopped and that the updated overlay was
built/sourced before restarting. The physical lidar node is now named
`/tb3_0/lidar`; `ros2 param get /tb3_0/lidar frame_id` shows its configured frame.

Upstream Humble references: [LD08 frame prefixing](https://github.com/ROBOTIS-GIT/ld08_driver/blob/humble/src/main.cpp),
[LDS-03 launch](https://github.com/ROBOTIS-GIT/coin_d4_driver/blob/humble/launch/single_lidar_node.launch.py),
and [TurtleBot3 odometry parameters](https://github.com/ROBOTIS-GIT/turtlebot3/blob/humble/turtlebot3_node/src/odometry.cpp).

## Send a curl POST automatically at power-on

Use the included systemd service on the physical robot if the POST should
run at power-on, independently of ROS bringup. It sends to
`http://tb3.local:8000/robot_data` using `curl`, discovers the robot's routed
IPv4 address with Python, and reports the name and ROS domain ID. If Wi-Fi, mDNS or the server
is unavailable, systemd retries every 10 seconds.

From the repository root on each robot, run the installer with its unique
dashboard name and ROS domain ID (defaults to 77). The robot needs Python 3,
curl, systemd, and a configured lab Wi-Fi connection.

```bash
sudo sh src/robots_bringup/boot/install-robot-ping.sh blinky 77 --heartbeat true --interval 20
```

Installation starts a check-in immediately and enables it for future boots,
even when nobody logs in. With `--heartbeat true`, the robot sends another
check-in after each interval (10 seconds by default), keeping its dashboard entry online and updating its
IP after a network change. With `--heartbeat false` (the default), it exits
after the first successful check-in. Rerun the installer to switch modes or set a different interval in whole seconds.
Check the latest attempt with:

```bash
journalctl -b -u robot-ping.service -n 30 --no-pager
```

A successful attempt logs `Robot boot POST sent`. In heartbeat mode the
service stays `active (running)`. In boot-only mode it becomes `active (exited)`.

When using this service, disable the existing bringup POST to avoid a second
report (rebuild/source the ROS package to get this launch option):

```bash
ros2 launch robots_bringup turtlebot3_robot.launch.py send_ping:=false
```

Retries can repeat a POST if the server accepted it but the response was lost;
the server should update the entry for the robot's name. A boot-only report
does not detect shutdowns or later IP changes.

## Three-Robot Simulation

```bash
ros2 launch robots_bringup multi_robot_sim.launch.py
```

By default this launches `tb3_0`, `tb3_1`, and `tb3_2` in the TurtleBot3
Gazebo world. Poses can be overridden if needed:

```bash
ros2 launch robots_bringup multi_robot_sim.launch.py \
  robot_poses:="-2.0,-1.0,0.01,0.0;0.8,0.0,0.01,0.0;2.0,1.0,0.01,0.0"
```

Simulation also publishes a shared TF root by default:

```text
world
  -> tb3_0/odom
  -> tb3_1/odom
  -> tb3_2/odom
```

Use `world` as the RViz Fixed Frame before SLAM and map merging are running.
Later, the mapping stack should own per-robot map topics such as `/tb3_0/map`,
`/tb3_1/map`, `/tb3_2/map`, and the final `/merged_map` output
