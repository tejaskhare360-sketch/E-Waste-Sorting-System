"""Command-line preview and capture tool for Android IP Webcam."""

from __future__ import annotations

import argparse
import logging
import os
from pathlib import Path
from typing import Optional, Sequence

import cv2

if __package__:
    from .ip_webcam import AndroidIpWebcam, save_timestamped_image
else:  # Support running ``python camera.py`` from this directory.
    from ip_webcam import AndroidIpWebcam, save_timestamped_image


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Preview or capture an Android IP Webcam MJPEG stream."
    )
    parser.add_argument(
        "--url",
        default=os.environ.get("ANDROID_IP_WEBCAM_URL"),
        help="MJPEG URL (or set ANDROID_IP_WEBCAM_URL)",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "captures",
        help="directory for timestamped images (default: edge/vision/captures)",
    )
    parser.add_argument(
        "--capture",
        action="store_true",
        help="save the next available frame and exit instead of opening a preview",
    )
    parser.add_argument(
        "--connect-timeout",
        type=float,
        default=5.0,
        help="HTTP connection timeout in seconds (default: 5)",
    )
    parser.add_argument(
        "--read-timeout",
        type=float,
        default=10.0,
        help="maximum wait for stream data in seconds (default: 10)",
    )
    return parser


def _preview(camera: AndroidIpWebcam, output_dir: Path) -> None:
    frame_iterator = camera.frames()
    try:
        for frame in frame_iterator:
            cv2.imshow("Android IP Webcam", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == ord("c"):
                saved_path = save_timestamped_image(frame, output_dir)
                print(f"Saved {saved_path}")
            elif key in (ord("q"), 27):
                break
    finally:
        frame_iterator.close()


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if not args.url:
        parser.error(
            "provide --url or set ANDROID_IP_WEBCAM_URL "
            "(for example http://PHONE_IP:8080/video)"
        )

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )
    try:
        with AndroidIpWebcam(
            args.url,
            connect_timeout=args.connect_timeout,
            read_timeout=args.read_timeout,
        ) as camera:
            if args.capture:
                frame = camera.capture()
                print(save_timestamped_image(frame, args.output_dir))
            else:
                _preview(camera, args.output_dir)
    except KeyboardInterrupt:
        return 130
    finally:
        cv2.destroyAllWindows()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
