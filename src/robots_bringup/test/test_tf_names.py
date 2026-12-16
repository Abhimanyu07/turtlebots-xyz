"""Tests for TF naming helpers."""

import pytest

from robots_bringup.tf_names import namespaced_frame
from robots_bringup.tf_names import normalize_namespace


def test_normalize_namespace_removes_outer_slashes():
    assert normalize_namespace('/tb3_0/') == 'tb3_0'


def test_namespaced_frame_prefixes_frame_id():
    assert namespaced_frame('tb3_0', 'base_link') == 'tb3_0/base_link'


def test_namespaced_frame_keeps_unprefixed_frame_without_namespace():
    assert namespaced_frame('', 'map') == 'map'


def test_namespaced_frame_rejects_empty_frame_id():
    with pytest.raises(ValueError):
        namespaced_frame('tb3_0', '')
