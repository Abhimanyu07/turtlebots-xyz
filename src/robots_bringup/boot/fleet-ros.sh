#!/bin/bash
# Fixed ROS operations shared by the bringup unit and the fleet agent.
set -e
# Manual drive uses only standard ROS messages. Its service account must not
# need access to the operator's private workspace or its setup hooks.
if [ "$1" = drive ]; then
    source /opt/ros/humble/setup.bash
    exec /usr/bin/python3 /usr/local/lib/tb3-fleet/fleet-drive.py
fi
source "${TB3_BASE_SETUP:?Set the local workspace setup.bash in bringup.env}"
root=/var/lib/tb3-fleet
case "$1" in
    build)
        cd "$2"
        colcon build --executor sequential --base-paths src --event-handlers console_direct+
        source install/local_setup.bash
        # A partial overlay is valid if the baseline already provides bringup.
        prefix=$(ros2 pkg prefix robots_bringup)
        test -r "$prefix/share/robots_bringup/launch/turtlebot3_robot.launch.py"
        ;;
    launch|health)
        version=$(cat "$root/active")
        if [[ "$version" != local ]]; then
            source "$root/releases/$version/install/local_setup.bash"
        fi
        if [[ "$1" == health ]]; then
            exec ros2 topic echo --once --qos-reliability best_effort "/$ROBOT_NAMESPACE/$2"
        fi
        exec ros2 launch robots_bringup turtlebot3_robot.launch.py \
            namespace:="$ROBOT_NAMESPACE" robot_name:="$ROBOT_NAME" \
            ros_domain_id:="$ROS_DOMAIN_ID" send_ping:=false
        ;;
    *) exit 2 ;;
esac
