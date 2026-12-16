"""Hardware driver settings matching the simulation's ROS frame names."""

import math

from robots_bringup.tf_names import namespaced_frame
from robots_bringup.tf_names import normalize_namespace


_LIDAR_NODES = {
    'LDS-01': ('hls_lfcd_lds_driver', 'hlds_laser_publisher'),
    'LDS-02': ('ld08_driver', 'ld08_driver'),
    'LDS-03': ('coin_d4_driver', 'single_coin_d4_node'),
}


def lidar_configuration(lds_model, namespace, port):
    """Set a complete frame ID without driver-side double prefixes."""
    try:
        package, executable = _LIDAR_NODES[lds_model]
    except KeyError as exc:
        supported = ', '.join(sorted(_LIDAR_NODES))
        raise ValueError(
            f'Unsupported lds_model {lds_model!r}. Expected {supported}.',
        ) from exc
    parameters = {'frame_id': namespaced_frame(namespace, 'base_scan')}
    if lds_model == 'LDS-02':
        # Humble LD08 prepends this parameter to frame_id. The ROS node
        # namespace is still set by PushRosNamespace in the parent group.
        # This driver autodetects its serial device and has no port parameter.
        parameters['namespace'] = ''
    else:
        parameters['port'] = port or (
            '/dev/tb3_lidar' if lds_model == 'LDS-03' else '/dev/ttyUSB0'
        )
    if lds_model == 'LDS-03':
        parameters['topic_name'] = 'scan'
    return package, executable, parameters


def turtlebot3_parameters(namespace):
    """Use Humble's odometry keys and let its driver prefix frames once."""
    return {
        'namespace': normalize_namespace(namespace),
        # diff_drive_controller is a node in the same process, not a
        # parameter prefix. Its Odometry class prepends namespace itself.
        'odometry.frame_id': 'odom',
        'odometry.child_frame_id': 'base_footprint',
    }


def world_transform_arguments(namespace, world_frame, pose):
    """Build a shared reference transform from an explicit x,y,yaw pose."""
    values = [value.strip() for value in pose.split(',')]
    try:
        valid = len(values) == 3 and all(
            math.isfinite(float(value)) for value in values
        )
    except ValueError:
        valid = False
    if not valid:
        raise ValueError(
            'Set world_pose:=x,y,yaw (metres, metres, radians) when '
            'publish_world_to_odom_tf:=true. Use the measured initial '
            'pose of this robot odometry origin, not a guessed offset.',
        )
    parent = namespaced_frame('', world_frame)
    child = namespaced_frame(namespace, 'odom')
    if parent == child:
        raise ValueError('world_frame must differ from the robot odom frame')
    return [
        '--x', values[0], '--y', values[1], '--z', '0.0',
        '--roll', '0.0', '--pitch', '0.0', '--yaw', values[2],
        '--frame-id', parent, '--child-frame-id', child,
    ]
