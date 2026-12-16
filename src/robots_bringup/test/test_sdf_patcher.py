"""Tests for TurtleBot3 Gazebo SDF frame patching."""

from robots_bringup.sdf_patcher import rewrite_turtlebot3_sdf


SDF_TEXT = """<?xml version="1.0" ?>
<sdf version="1.5">
  <model name="turtlebot3_waffle">
    <link name="base_scan">
      <sensor name="hls_lfcd_lds" type="ray">
        <plugin name="turtlebot3_laserscan" filename="ray.so">
          <frame_name>base_scan</frame_name>
        </plugin>
      </sensor>
    </link>
    <link name="imu_link">
      <sensor name="tb3_imu" type="imu">
        <plugin name="turtlebot3_imu" filename="imu.so" />
      </sensor>
    </link>
    <link name="camera_link">
      <sensor name="camera" type="camera">
        <plugin name="camera_driver" filename="camera.so" />
      </sensor>
    </link>
    <plugin name="turtlebot3_diff_drive" filename="diff_drive.so">
      <odometry_frame>odom</odometry_frame>
      <robot_base_frame>base_footprint</robot_base_frame>
    </plugin>
  </model>
</sdf>
"""


def test_rewrite_turtlebot3_sdf_prefixes_ros_frame_ids():
    patched = rewrite_turtlebot3_sdf(SDF_TEXT, 'tb3_1')

    assert '<odometry_frame>tb3_1/odom</odometry_frame>' in patched
    assert '<robot_base_frame>tb3_1/base_footprint</robot_base_frame>' in patched
    assert '<frame_name>tb3_1/base_scan</frame_name>' in patched
    assert '<frame_name>tb3_1/imu_link</frame_name>' in patched
    assert '<frame_name>tb3_1/camera_link</frame_name>' in patched
