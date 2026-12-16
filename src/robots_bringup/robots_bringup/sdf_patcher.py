"""Patch TurtleBot3 Gazebo SDF files for namespaced ROS frames."""

from xml.etree import ElementTree

from robots_bringup.tf_names import namespaced_frame
from robots_bringup.tf_names import normalize_namespace


def rewrite_turtlebot3_sdf(sdf_text, namespace):
    """Return SDF text whose ROS-facing frame IDs belong to ``namespace``."""
    clean_namespace = normalize_namespace(namespace)
    root = ElementTree.fromstring(sdf_text)

    _set_all(root, 'odometry_frame', namespaced_frame(clean_namespace, 'odom'))
    _set_all(root, 'robot_base_frame', namespaced_frame(clean_namespace, 'base_footprint'))

    for frame_name in root.iter('frame_name'):
        if _clean_text(frame_name.text) == 'base_scan':
            frame_name.text = namespaced_frame(clean_namespace, 'base_scan')

    _set_plugin_child(
        root,
        plugin_name='turtlebot3_imu',
        child_tag='frame_name',
        value=namespaced_frame(clean_namespace, 'imu_link'),
    )
    _set_plugin_child(
        root,
        plugin_name='camera_driver',
        child_tag='frame_name',
        value=namespaced_frame(clean_namespace, 'camera_link'),
    )

    return '<?xml version="1.0" ?>\n' + ElementTree.tostring(root, encoding='unicode')


def _set_all(root, tag, value):
    for element in root.iter(tag):
        element.text = value


def _set_plugin_child(root, plugin_name, child_tag, value):
    plugin = _find_plugin(root, plugin_name)
    if plugin is None:
        return

    child = plugin.find(child_tag)
    if child is None:
        child = ElementTree.SubElement(plugin, child_tag)
    child.text = value


def _find_plugin(root, plugin_name):
    for plugin in root.iter('plugin'):
        if plugin.attrib.get('name') == plugin_name:
            return plugin
    return None


def _clean_text(value):
    if value is None:
        return ''
    return value.strip().strip('/')
