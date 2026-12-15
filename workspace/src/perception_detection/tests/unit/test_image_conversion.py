import numpy as np
import pytest

from perception_detection.image_conversion import image_msg_to_bgr


def test_rgb8_is_returned_as_bgr():
    rgb = np.array([[[10, 20, 30], [40, 50, 60]]], dtype=np.uint8)
    out = image_msg_to_bgr("rgb8", 1, 2, 6, rgb.tobytes())
    assert out.tolist() == [[[30, 20, 10], [60, 50, 40]]]


def test_row_padding_is_ignored():
    row = bytes([1, 2, 3, 4, 5, 6]) + bytes(2)
    out = image_msg_to_bgr("bgr8", 2, 2, 8, row * 2)
    assert out.shape == (2, 2, 3)
    assert out[1, 1].tolist() == [4, 5, 6]


def test_alpha_channel_is_dropped():
    out = image_msg_to_bgr("bgra8", 1, 1, 4, bytes([1, 2, 3, 255]))
    assert out.tolist() == [[[1, 2, 3]]]


def test_unsupported_encoding_raises():
    with pytest.raises(ValueError):
        image_msg_to_bgr("mono16", 1, 1, 2, bytes(2))
