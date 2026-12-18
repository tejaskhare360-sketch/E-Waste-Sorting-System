"""Camera utilities for the edge vision pipeline."""

from .ip_webcam import AndroidIpWebcam, save_timestamped_image

__all__ = ["AndroidIpWebcam", "save_timestamped_image"]
