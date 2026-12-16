"""Smoke tests for robots_bringup launch files."""

import importlib.util
import os
from pathlib import Path
import tempfile

os.environ.setdefault(
    'ROS_LOG_DIR',
    str(Path(tempfile.gettempdir()) / 'robots_bringup_test_logs'),
)

from launch import LaunchDescription  # noqa: E402
from launch import LaunchContext  # noqa: E402
from launch_ros.actions import Node  # noqa: E402
from launch_ros.utilities import evaluate_parameters  # noqa: E402
from launch_ros.utilities import normalize_parameters  # noqa: E402
import pytest  # noqa: E402


def test_single_robot_launch_description_loads():
    module = _load_launch_file('turtlebot3_robot.launch.py')

    assert isinstance(module.generate_launch_description(), LaunchDescription)


def test_multi_robot_sim_launch_description_loads():
    module = _load_launch_file('multi_robot_sim.launch.py')

    assert isinstance(module.generate_launch_description(), LaunchDescription)


@pytest.mark.parametrize('lds_model', ['LDS-01', 'LDS-02', 'LDS-03'])
def test_physical_launch_configures_driver_directly(
    tmp_path, monkeypatch, lds_model,
):
    """Evaluate actual ROS launch parameters without starting hardware."""
    module = _load_launch_file('turtlebot3_robot.launch.py')

    class RecordingNode(Node):
        """Capture input parameters while constructing real launch actions."""

        def __init__(self, **kwargs):
            """Record public constructor arguments for parameter evaluation."""
            self.test_parameters = kwargs.get('parameters', [])
            super().__init__(**kwargs)

    monkeypatch.setattr(module, 'Node', RecordingNode)
    monkeypatch.setattr(module, 'get_package_share_directory',
                        lambda package: str(tmp_path / package))
    vendor_params = tmp_path / 'coin_d4_driver/params/single_lidar_node.yaml'
    vendor_params.parent.mkdir(parents=True)
    vendor_params.write_text(
        '/**:\n  ros__parameters:\n    frame_id: base_scan\n',
    )
    context = LaunchContext()
    context.launch_configurations.update({
        'namespace': 'tb3_1', 'model': 'waffle', 'lds_model': lds_model,
        'tb3_param_file': '/unused/hardware.yaml', 'use_sim_time': 'false',
        'usb_port': '/dev/ttyACM0', 'lidar_port': '/dev/test_lidar',
        'publish_world_to_odom_tf': 'true', 'world_frame': 'world',
        'world_pose': '1.0,2.0,0.5',
    })
    group = module._launch_robot(context)[0]
    nodes = [action for action in group.get_sub_entities()
             if isinstance(action, Node)]
    lidar = next(node for node in nodes if node.node_package in {
        'hls_lfcd_lds_driver', 'ld08_driver', 'coin_d4_driver',
    })
    evaluated = evaluate_parameters(
        context, normalize_parameters(lidar.test_parameters),
    )
    assert evaluated[-1]['frame_id'] == 'tb3_1/base_scan'
    assert evaluated[-1]['use_sim_time'] is False
    if lds_model == 'LDS-02':
        assert evaluated[-1]['namespace'] == ''
    if lds_model == 'LDS-03':
        assert evaluated[0] == vendor_params
    controller = next(node for node in nodes
                      if node.node_package == 'turtlebot3_node')
    controller_params = evaluate_parameters(
        context, normalize_parameters(controller.test_parameters),
    )[-1]
    assert controller_params['namespace'] == 'tb3_1'
    assert controller_params['odometry.frame_id'] == 'odom'
    assert controller_params['odometry.child_frame_id'] == 'base_footprint'


def _load_launch_file(file_name):
    launch_path = Path(__file__).parents[1] / 'launch' / file_name
    spec = importlib.util.spec_from_file_location(file_name, launch_path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module
