"""Utilities for stable robot namespaces and TF frame names."""


def normalize_namespace(namespace):
    """Return a ROS namespace without leading or trailing slashes."""
    if namespace is None:
        return ''
    return str(namespace).strip().strip('/')


def namespaced_frame(namespace, frame_id):
    """Return ``frame_id`` prefixed with ``namespace`` for multi-robot TF."""
    clean_namespace = normalize_namespace(namespace)
    clean_frame = str(frame_id).strip().strip('/')
    if not clean_frame:
        raise ValueError('frame_id must not be empty')
    if not clean_namespace:
        return clean_frame
    return f'{clean_namespace}/{clean_frame}'
