"""Launch three namespaced TurtleBot3 robots in Gazebo."""

from pathlib import Path
import tempfile

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.actions import GroupAction
from launch.actions import IncludeLaunchDescription
from launch.actions import OpaqueFunction
from launch.actions import SetEnvironmentVariable
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command
from launch.substitutions import EnvironmentVariable
from launch.substitutions import LaunchConfiguration
from launch.substitutions import PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.actions import PushRosNamespace
from launch_ros.substitutions import FindPackageShare

from robots_bringup.sdf_patcher import rewrite_turtlebot3_sdf
from robots_bringup.tf_names import namespaced_frame
from robots_bringup.tf_names import normalize_namespace


def generate_launch_description():
    """Create the multi-robot simulation launch description."""
    world = LaunchConfiguration('world')
    gui = LaunchConfiguration('gui')
    gazebo_share = FindPackageShare('gazebo_ros')

    gzserver = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution([
                gazebo_share,
                'launch',
                'gzserver.launch.py',
            ]),
        ),
        launch_arguments={'world': world}.items(),
    )
    gzclient = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            PathJoinSubstitution([
                gazebo_share,
                'launch',
                'gzclient.launch.py',
            ]),
        ),
        condition=IfCondition(gui),
    )
    default_poses = (
        '-2.0,-1.0,0.01,0.0;'
        '0.8,0.0,0.01,0.0;'
        '2.0,1.0,0.01,0.0'
    )

    return LaunchDescription([
        DeclareLaunchArgument(
            'ros_domain_id',
            default_value='77',
            description='ROS 2 domain ID forced for all launched processes.',
        ),
        SetEnvironmentVariable(
            name='ROS_DOMAIN_ID',
            value=LaunchConfiguration('ros_domain_id'),
        ),
        DeclareLaunchArgument(
            'model',
            default_value=EnvironmentVariable(
                'TURTLEBOT3_MODEL',
                default_value='waffle',
            ),
            description='TurtleBot3 model: burger, waffle, or waffle_pi',
        ),
        DeclareLaunchArgument(
            'use_sim_time',
            default_value='true',
            description='Use Gazebo simulation clock',
        ),
        DeclareLaunchArgument(
            'gui',
            default_value='true',
            description='Start the Gazebo client',
        ),
        DeclareLaunchArgument(
            'world',
            default_value=PathJoinSubstitution([
                FindPackageShare('turtlebot3_gazebo'),
                'worlds',
                'turtlebot3_world.world',
            ]),
            description='Gazebo world file',
        ),
        DeclareLaunchArgument(
            'world_frame',
            default_value='world',
            description='Shared parent TF frame for simulated robots',
        ),
        DeclareLaunchArgument(
            'publish_world_to_odom_tf',
            default_value='true',
            description='Publish static world-to-robot-odom transforms',
        ),
        DeclareLaunchArgument(
            'robot_namespaces',
            default_value='tb3_0,tb3_1,tb3_2',
            description='Comma-separated robot namespaces',
        ),
        DeclareLaunchArgument(
            'robot_poses',
            default_value=default_poses,
            description='Semicolon-separated x,y,z,yaw poses',
        ),
        gzserver,
        gzclient,
        OpaqueFunction(function=_simulation_robots),
    ])


def _simulation_robots(context):
    model = LaunchConfiguration('model').perform(context)
    namespaces = _split_namespaces(
        LaunchConfiguration('robot_namespaces').perform(context),
    )
    poses = _split_poses(LaunchConfiguration('robot_poses').perform(context))
    world_frame = LaunchConfiguration('world_frame').perform(context)
    publish_world_to_odom_tf = LaunchConfiguration('publish_world_to_odom_tf')

    if len(namespaces) != len(poses):
        raise RuntimeError(
            'robot_namespaces and robot_poses must have the same length',
        )

    gazebo_share = Path(get_package_share_directory('turtlebot3_gazebo'))
    description_share = Path(
        get_package_share_directory('turtlebot3_description'),
    )
    base_sdf = gazebo_share / 'models' / f'turtlebot3_{model}' / 'model.sdf'
    urdf_path = description_share / 'urdf' / f'turtlebot3_{model}.urdf'

    output_dir = Path(tempfile.gettempdir()) / 'robots_bringup'
    output_dir.mkdir(parents=True, exist_ok=True)

    base_sdf_text = base_sdf.read_text(encoding='utf-8')
    use_sim_time = LaunchConfiguration('use_sim_time')

    actions = []
    for namespace, pose in zip(namespaces, poses):
        sdf_path = output_dir / f'turtlebot3_{model}_{namespace}.sdf'
        sdf_path.write_text(
            rewrite_turtlebot3_sdf(base_sdf_text, namespace),
            encoding='utf-8',
        )
        actions.append(_robot_group(namespace, pose, urdf_path, sdf_path,
                                    use_sim_time, world_frame,
                                    publish_world_to_odom_tf))

    return actions


def _robot_group(namespace, pose, urdf_path, sdf_path, use_sim_time,
                 world_frame, publish_world_to_odom_tf):
    x_pose, y_pose, z_pose, yaw = pose
    namespace_prefix = f'{namespace}/' if namespace else ''
    robot_description = Command([
        'xacro ',
        str(urdf_path),
        ' namespace:=',
        namespace_prefix,
    ])

    return GroupAction([
        PushRosNamespace(namespace),
        Node(
            package='robots_bringup',
            executable='prefix_joint_states',
            output='screen',
            parameters=[{'namespace': namespace}],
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
            package='tf2_ros',
            executable='static_transform_publisher',
            name='world_to_odom_tf',
            arguments=[
                '--x', x_pose,
                '--y', y_pose,
                '--z', '0.0',
                '--roll', '0.0',
                '--pitch', '0.0',
                '--yaw', yaw,
                '--frame-id', world_frame,
                '--child-frame-id', namespaced_frame(namespace, 'odom'),
            ],
            condition=IfCondition(publish_world_to_odom_tf),
        ),
        Node(
            package='gazebo_ros',
            executable='spawn_entity.py',
            arguments=[
                '-entity', namespace,
                '-file', str(sdf_path),
                '-x', x_pose,
                '-y', y_pose,
                '-z', z_pose,
                '-Y', yaw,
                '-robot_namespace', namespace,
            ],
            output='screen',
        ),
    ])


def _split_namespaces(value):
    return [
        normalize_namespace(namespace)
        for namespace in value.split(',')
        if normalize_namespace(namespace)
    ]


def _split_poses(value):
    poses = []
    for pose_text in value.split(';'):
        pose_values = [part.strip() for part in pose_text.split(',')]
        if len(pose_values) != 4:
            raise RuntimeError(
                'Each robot pose must contain x,y,z,yaw values',
            )
        poses.append(tuple(pose_values))
    return poses
