"""Launch one namespaced TurtleBot3 robot."""

import os
from pathlib import Path
import sys

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import ExecuteProcess
from launch.actions import GroupAction
from launch.actions import OpaqueFunction
from launch.actions import SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.substitutions import Command
from launch.substitutions import EnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.actions import PushRosNamespace
from launch_ros.parameter_descriptions import ParameterValue

from robots_bringup.hardware_config import lidar_configuration
from robots_bringup.hardware_config import turtlebot3_parameters
from robots_bringup.hardware_config import world_transform_arguments
from robots_bringup.tf_names import normalize_namespace


def generate_launch_description():
    """Create the single-robot bringup launch description."""
    return LaunchDescription([
        DeclareLaunchArgument(
            'ros_domain_id',
            default_value='77',
            description='ROS 2 domain ID forced for this launched robot.',
        ),
        SetEnvironmentVariable(
            name='ROS_DOMAIN_ID',
            value=LaunchConfiguration('ros_domain_id'),
        ),
        DeclareLaunchArgument(
            'robot_name',
            default_value='blinky',
            description='Robot name reported to the IP directory.',
        ),
        DeclareLaunchArgument(
            'send_ping',
            default_value='true',
            description='Send a bringup POST; disable with the boot service.',
        ),
        ExecuteProcess(
            cmd=[
                sys.executable, '-m', 'robots_bringup.robot_ping',
                '--name', LaunchConfiguration('robot_name'),
            ],
            # Preserve the terminal export for the POST, independently of
            # SetEnvironmentVariable above changing the ROS nodes' domain.
            additional_env={
                'ROS_DOMAIN_ID': os.environ.get('ROS_DOMAIN_ID', ''),
            },
            name='robot_ping',
            output='screen',
            condition=IfCondition(LaunchConfiguration('send_ping')),
        ),
        DeclareLaunchArgument(
            'namespace',
            default_value=EnvironmentVariable(
                'ROBOT_NAMESPACE',
                default_value='tb3_0',
            ),
            description='Stable robot namespace, for example tb3_0.',
        ),
        DeclareLaunchArgument(
            'model',
            default_value=EnvironmentVariable(
                'TURTLEBOT3_MODEL',
                default_value='waffle',
            ),
            description='TurtleBot3 model: burger, waffle, or waffle_pi.',
        ),
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='false',
            description='Use simulation clock.',
        ),
        DeclareLaunchArgument(
            'usb_port',
            default_value='/dev/ttyACM0',
            description='OpenCR USB port.',
        ),
        DeclareLaunchArgument(
            'lidar_port',
            default_value='',
            description='Lidar port override; empty uses driver default.',
        ),
        DeclareLaunchArgument(
            'lds_model',
            default_value=EnvironmentVariable(
                'LDS_MODEL',
                default_value='LDS-01',
            ),
            description='TurtleBot3 lidar model: LDS-01, LDS-02, or LDS-03.',
        ),
        DeclareLaunchArgument(
            'tb3_param_file',
            default_value='',
            description='Optional TurtleBot3 node parameter YAML override.',
        ),
        DeclareLaunchArgument(
            'world_frame',
            default_value='world',
            description='Shared reference frame for viewing physical robots.',
        ),
        DeclareLaunchArgument(
            'publish_world_to_odom_tf',
            default_value='false',
            description='Publish a measured static world-to-odom transform.',
        ),
        DeclareLaunchArgument(
            'world_pose',
            default_value='',
            description='Initial odom pose: x,y,yaw in metres/radians.',
        ),
        OpaqueFunction(function=_launch_robot),
    ])


def _launch_robot(context):
    namespace = normalize_namespace(
        LaunchConfiguration('namespace').perform(context),
    )
    model = LaunchConfiguration('model').perform(context)
    lds_model = LaunchConfiguration('lds_model').perform(context)
    tb3_param_file = LaunchConfiguration('tb3_param_file').perform(context)
    world_actions = []
    if IfCondition(
        LaunchConfiguration('publish_world_to_odom_tf'),
    ).evaluate(context):
        world_actions.append(Node(
            package='tf2_ros',
            executable='static_transform_publisher',
            name='world_to_odom_tf',
            arguments=world_transform_arguments(
                namespace,
                LaunchConfiguration('world_frame').perform(context),
                LaunchConfiguration('world_pose').perform(context),
            ),
            parameters=[{'use_sim_time': LaunchConfiguration('use_sim_time')}],
        ))

    if not tb3_param_file:
        tb3_param_file = _default_tb3_param_file(model)

    description_share = get_package_share_directory('turtlebot3_description')
    urdf_path = Path(description_share) / 'urdf' / f'turtlebot3_{model}.urdf'
    namespace_prefix = f'{namespace}/' if namespace else ''

    robot_description = Command([
        'xacro ',
        str(urdf_path),
        ' namespace:=',
        namespace_prefix,
    ])

    use_sim_time = LaunchConfiguration('use_sim_time')
    usb_port = LaunchConfiguration('usb_port')
    lidar_package, lidar_executable, lidar_params = lidar_configuration(
        lds_model, namespace,
        LaunchConfiguration('lidar_port').perform(context),
    )
    lidar_parameters = []
    if lds_model == 'LDS-03':
        # Retain the vendor baud rate, model and scan settings, then override
        # identity/port explicitly; the vendor launch ignores frame_id args.
        lidar_parameters.append(str(
            Path(get_package_share_directory(lidar_package))
            / 'params' / 'single_lidar_node.yaml'
        ))
    lidar_parameters.append({
        **{key: ParameterValue(value, value_type=str)
           for key, value in lidar_params.items()},
        'use_sim_time': use_sim_time,
    })
    controller_parameters = {
        key: ParameterValue(value, value_type=str)
        for key, value in turtlebot3_parameters(namespace).items()
    }

    robot_group = GroupAction([
        PushRosNamespace(namespace),
        *world_actions,
        Node(
            package='robots_bringup',
            executable='prefix_joint_states',
            output='screen',
            parameters=[{
                'namespace': namespace, 'use_sim_time': use_sim_time,
            }],
        ),
        Node(
            package='robot_state_publisher',
            executable='robot_state_publisher',
            output='screen',
            remappings=[
                ('joint_states', 'joint_states_prefixed'),
                ('tf', '/tf'),
                ('tf_static', '/tf_static'),
            ],
            parameters=[{
                'robot_description': robot_description,
                'use_sim_time': use_sim_time,
            }],
        ),
        Node(
            package=lidar_package,
            executable=lidar_executable,
            name='lidar',
            output='screen',
            parameters=lidar_parameters,
            remappings=[('/scan', 'scan')],
            sigterm_timeout='15',
            sigkill_timeout='15',
        ),
        Node(
            package='turtlebot3_node',
            executable='turtlebot3_ros',
            output='screen',
            remappings=[('tf', '/tf'), ('tf_static', '/tf_static')],
            parameters=[
                tb3_param_file,
                {
                    **controller_parameters,
                    'use_sim_time': use_sim_time,
                },
            ],
            arguments=['-i', usb_port],
        ),
    ])

    return [robot_group]


def _default_tb3_param_file(model):
    bringup_share = Path(get_package_share_directory('turtlebot3_bringup'))
    ros_distro = os.environ.get('ROS_DISTRO', 'humble')
    candidates = [
        bringup_share / 'param' / ros_distro / f'{model}.yaml',
        bringup_share / 'param' / f'{model}.yaml',
    ]
    for candidate in candidates:
        if candidate.is_file():
            return str(candidate)
    return str(candidates[-1])
