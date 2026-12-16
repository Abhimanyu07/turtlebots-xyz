"""Tests for joint-state namespace prefixing."""

from robots_bringup.prefix_joint_states import prefixed_joint_name
from robots_bringup.prefix_joint_states import prefix_joint_names


def test_prefixed_joint_name_adds_namespace():
    assert prefixed_joint_name('tb3_0', 'wheel_left_joint') == (
        'tb3_0/wheel_left_joint'
    )


def test_prefixed_joint_name_does_not_double_prefix():
    assert prefixed_joint_name('tb3_0', 'tb3_0/wheel_left_joint') == (
        'tb3_0/wheel_left_joint'
    )


def test_prefixed_joint_name_handles_empty_namespace():
    assert prefixed_joint_name('', 'wheel_left_joint') == 'wheel_left_joint'


def test_prefix_joint_names_preserves_order():
    assert prefix_joint_names(
        'tb3_2',
        ['wheel_left_joint', 'wheel_right_joint'],
    ) == ['tb3_2/wheel_left_joint', 'tb3_2/wheel_right_joint']
