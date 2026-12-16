"""Check hardware frames against the simulation's published frame contract."""

import xml.etree.ElementTree as ET

import pytest

from robots_bringup.hardware_config import lidar_configuration
from robots_bringup.hardware_config import turtlebot3_parameters
from robots_bringup.hardware_config import world_transform_arguments
from robots_bringup.sdf_patcher import rewrite_turtlebot3_sdf


@pytest.mark.parametrize('namespace', ['', 'tb3_0', '/tb3_1/'])
@pytest.mark.parametrize('lds_model', ['LDS-01', 'LDS-02', 'LDS-03'])
def test_hardware_scan_frame_matches_simulation(namespace, lds_model):
    """Match the SDF scan frame after applying each driver's prefix rules."""
    sdf = '<sdf><plugin><frame_name>base_scan</frame_name></plugin></sdf>'
    simulated = ET.fromstring(rewrite_turtlebot3_sdf(sdf, namespace))
    _, _, params = lidar_configuration(lds_model, namespace, '/dev/test_lidar')
    # LD08 applies namespace itself; the other drivers use frame_id directly.
    prefix = params.get('namespace', '')
    hardware_frame = (
        f'{prefix}/{params["frame_id"]}' if prefix else params['frame_id']
    )
    assert hardware_frame == simulated.find('.//frame_name').text
    if lds_model != 'LDS-02':
        assert params['port'] == '/dev/test_lidar'


@pytest.mark.parametrize('namespace', ['', 'tb3_0', '/tb3_1/'])
def test_hardware_odometry_matches_simulation(namespace):
    """Apply Humble's namespace behavior and compare both odometry frames."""
    sdf = '<sdf><odometry_frame/><robot_base_frame/></sdf>'
    simulated = ET.fromstring(rewrite_turtlebot3_sdf(sdf, namespace))
    params = turtlebot3_parameters(namespace)
    prefix = params['namespace'] + '/' if params['namespace'] else ''
    assert prefix + params['odometry.frame_id'] == (
        simulated.find('odometry_frame').text
    )
    assert prefix + params['odometry.child_frame_id'] == (
        simulated.find('robot_base_frame').text
    )


def test_two_robots_have_distinct_scan_frames():
    """Never advertise the same physical sensor frame for two robots."""
    first = lidar_configuration('LDS-02', 'tb3_0', '')[2]
    second = lidar_configuration('LDS-02', 'tb3_1', '')[2]
    assert first['frame_id'] != second['frame_id']


def test_lds03_settings_override_vendor_frame_and_topic():
    """Keep the topic relative so ROS namespaces separate the robot scans."""
    package, executable, params = lidar_configuration(
        'LDS-03', 'tb3_2', '/dev/tb3_lidar',
    )
    assert package == 'coin_d4_driver'
    assert executable == 'single_coin_d4_node'
    assert params['frame_id'] == 'tb3_2/base_scan'
    assert params['topic_name'] == 'scan'


@pytest.mark.parametrize('pose', ['', '0,0', '0,0,0,0', 'a,0,0', 'nan,0,0',
                                  '0,inf,0'])
def test_world_transform_requires_explicit_finite_pose(pose):
    """Do not invent physical robot starting positions."""
    with pytest.raises(ValueError, match='world_pose'):
        world_transform_arguments('tb3_0', 'world', pose)


def test_world_transform_uses_measured_pose():
    """Use supplied translation/yaw while keeping the simulation's TF names."""
    args = world_transform_arguments('/tb3_1/', 'world', '1.25,-0.5,1.57')
    values = dict(zip(args[::2], args[1::2]))
    assert values['--x'] == '1.25'
    assert values['--y'] == '-0.5'
    assert values['--yaw'] == '1.57'
    assert values['--frame-id'] == 'world'
    assert values['--child-frame-id'] == 'tb3_1/odom'


def test_invalid_driver_and_self_transform_rejected():
    """Reject unsupported drivers and TF self edges at launch setup."""
    with pytest.raises(ValueError, match='Unsupported lds_model'):
        lidar_configuration('unknown', 'tb3_0', '')
    with pytest.raises(ValueError, match='must differ'):
        world_transform_arguments('tb3_0', 'tb3_0/odom', '0,0,0')
