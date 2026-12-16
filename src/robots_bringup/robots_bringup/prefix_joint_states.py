"""Publish JointState messages with namespaced joint names."""

from sensor_msgs.msg import JointState

import rclpy
from rclpy.node import Node

from robots_bringup.tf_names import namespaced_frame
from robots_bringup.tf_names import normalize_namespace


def prefixed_joint_name(namespace, joint_name):
    """Return ``joint_name`` prefixed with ``namespace`` when needed."""
    clean_namespace = normalize_namespace(namespace)
    clean_joint = str(joint_name).strip().strip('/')
    if not clean_namespace or not clean_joint:
        return clean_joint
    if clean_joint.startswith(f'{clean_namespace}/'):
        return clean_joint
    return namespaced_frame(clean_namespace, clean_joint)


def prefix_joint_names(namespace, joint_names):
    """Return joint names that match a namespaced TurtleBot3 URDF."""
    return [
        prefixed_joint_name(namespace, joint_name)
        for joint_name in joint_names
    ]


class PrefixJointStates(Node):
    """Bridge Gazebo or robot joint states into namespaced URDF joint names."""

    def __init__(self):
        """Create the joint-state subscription and publisher."""
        super().__init__('prefix_joint_states')
        self.declare_parameter('namespace', '')
        self.declare_parameter('input_topic', 'joint_states')
        self.declare_parameter('output_topic', 'joint_states_prefixed')

        self._namespace = normalize_namespace(
            self.get_parameter('namespace').value,
        )
        input_topic = self.get_parameter('input_topic').value
        output_topic = self.get_parameter('output_topic').value
        self._publisher = self.create_publisher(JointState, output_topic, 10)
        self.create_subscription(JointState, input_topic, self._on_joint_state,
                                 10)
        self.get_logger().info(
            'Prefixing joint states from %s to %s with namespace %s.' %
            (input_topic, output_topic, self._namespace or '<none>'),
        )

    def _on_joint_state(self, msg):
        output = JointState()
        output.header = msg.header
        output.name = prefix_joint_names(self._namespace, msg.name)
        output.position = msg.position
        output.velocity = msg.velocity
        output.effort = msg.effort
        self._publisher.publish(output)


def main(args=None):
    """Run the joint-state prefix bridge."""
    rclpy.init(args=args)
    node = PrefixJointStates()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
