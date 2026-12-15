import numpy as np

_CHANNELS = {"bgr8": 3, "rgb8": 3, "bgra8": 4, "rgba8": 4}


def image_msg_to_bgr(encoding: str, height: int, width: int, step: int, data: bytes) -> np.ndarray:
    """Convert raw sensor_msgs/Image fields to an HxWx3 uint8 BGR array."""
    if encoding not in _CHANNELS:
        raise ValueError(f"unsupported image encoding '{encoding}'")
    channels = _CHANNELS[encoding]
    rows = np.frombuffer(data, dtype=np.uint8).reshape(height, step)
    image = rows[:, : width * channels].reshape(height, width, channels)
    if encoding.startswith("rgb"):
        image = image[:, :, 2::-1]
    else:
        image = image[:, :, :3]
    return np.ascontiguousarray(image)
