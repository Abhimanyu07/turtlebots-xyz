# How the fleet works

A robot has three useful identifiers. Its directory **name** (for example `blinky`) identifies its card and pairing. Its **ROS namespace** (for example `tb3_0`) identifies its topics and frames. Its **ROS domain ID** (77 by default) selects the discovery domain shared with the workstation. Two robots can share a domain while keeping separate namespaces. The fleet agent connects outbound, so a change of robot IP does not require re-enrollment.

## Processes and data flow

| Component | Responsibility |
| --- | --- |
| [Physical and simulation launch files](../src/robots_bringup/launch/) | Configure the base, lidar, descriptions, namespaces and transforms. Simulation also spawns Gazebo models. |
| [Directory server](../tb3_tools/tb3_ping/main.py) | Advertises the laptop via mDNS, accepts heartbeat POSTs, and renders recent observations from memory. |
| [Fleet server](../tb3_tools/tb3_ping/fleet.py) | Authenticates operators and agents over HTTPS, stores assignments and reports in SQLite, and serves signed releases. |
| [Robot agent](../src/robots_bringup/boot/fleet-agent.py) | Polls for assignments and short-lived commands, builds overlays, checks startup, and reports journal output. |
| [ROS service wrapper](../src/robots_bringup/boot/fleet-ros.sh) | Sources the configured underlay and active overlay for launch and topic health checks. |
| [Browser input](../tb3_tools/tb3_ping/static/drive.js) and [drive receiver](../src/robots_bringup/boot/fleet-drive.py) | Translate a held key into a short-lived velocity command for one robot. |

## From power-on to a running robot

1. After networking becomes available, `robot-ping.service` posts the robot identity to port 8000. In heartbeat mode it repeats. The HTTP directory marks a robot offline after the greater of 20 seconds or twice its advertised interval. Restarting the directory clears its in-memory list.
2. On a paired robot, `tb3-fleet-agent.service` reads its own credential and polls the HTTPS server roughly every two seconds. Fleet cards use these reports for online status and show the actual bringup service state. A directory heartbeat alone cannot enable controls.
3. **Start bringup** queues a request for the enrolled agent. Start and Stop expire after 20 seconds. The agent records the command ID to avoid replay and invokes the designated systemd unit. **View logs** displays the latest journal lines reported by the robot.
4. While bringup runs, the companion drive receiver polls for input separately. One panel owns the robot at a time. Numbered inputs prevent a delayed keydown from superseding a later release. The receiver checks the deadline locally and publishes zero velocity when a manual motion command expires. Drive sessions live in memory and expire after 0.6 seconds without renewal.

## Release lifecycle

Publishing archives a ROS source tree and signs a manifest containing its version, SHA-256 digest, optional Debian package requirements, and optional startup health topic. Assignments persist across disconnects. On reconnect, the agent checks the signature against the paired public key, verifies the archive, and builds a separate colcon overlay before marking it ready.

Activation happens on Start with bringup stopped. The previous release is retained. A named health topic must produce a message in the robot namespace within 30 seconds; the default check observes the launch process for five seconds. A failed check restores the previous local selection and leaves the service stopped. To resume, assign that version on the card and start it. The release updates ROS workspace code. System packages, device permissions, and fleet-agent upgrades are provisioned separately.

## Where to look when something fails

| Symptom | First check |
| --- | --- |
| Robot missing on port 8000 | On the robot run `getent hosts tb3.local` and `journalctl -b -u robot-ping.service -n 30`. |
| Directory online but fleet card offline | Check the pairing name, laptop hostname, and `journalctl -b -u tb3-fleet-agent.service -n 30`. |
| Local bringup fails | Check `TB3_BASE_SETUP` in `/etc/tb3-fleet/bringup.env`, model and lidar settings, and the card's latest logs. |
| Assigned release fails to build | Read `/var/lib/tb3-fleet/releases/<version>/build.log` on the robot and the error on its card. |
| Control stays disabled | Confirm bringup is running, then inspect `systemctl status tb3-fleet-drive.service` on the robot. |
| RViz shows a missing transform | Check the scan header, fixed frame, namespace and domain using the [ROS reference](ros-bringup.md). |

[ROS frames and hardware](ros-bringup.md) · [Directory protocol and networking](robot-directory.md) · [Fleet installation and operation](fleet.md)
