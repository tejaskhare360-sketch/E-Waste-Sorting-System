"""Local settings and Android IP Webcam URL validation."""

from __future__ import annotations

import json
import os
import tempfile
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit


PACKAGE_DIR = Path(__file__).resolve().parent
DEFAULT_CONFIG_PATH = PACKAGE_DIR / "config.json"


def validate_camera_url(value: str) -> str:
    """Validate a user-supplied IP Webcam URL without persisting secrets."""
    if not isinstance(value, str):
        raise ValueError("Camera URL must be a string")
    value = value.strip()
    if not value or len(value) > 2048:
        raise ValueError("Camera URL must contain 1 to 2048 characters")
    try:
        parsed = urlsplit(value)
        # Accessing port also validates malformed ports such as :abc or :99999.
        _ = parsed.port
    except ValueError as exc:
        raise ValueError("Camera URL is malformed") from exc
    if parsed.scheme.lower() not in {"http", "https"}:
        raise ValueError("Camera URL must use http:// or https://")
    if not parsed.hostname or parsed.username or parsed.password:
        raise ValueError("Camera URL must have a host and must not contain credentials")
    if parsed.fragment:
        raise ValueError("Camera URL must not contain a fragment")
    return value


@dataclass(frozen=True)
class AgentConfig:
    camera_url: str = ""


class ConfigStore:
    """Read and atomically update the local last-used camera URL."""

    def __init__(self, path: Path | str | None = None) -> None:
        configured_path = path or os.environ.get("EDGE_AGENT_CONFIG")
        self.path = Path(configured_path) if configured_path else DEFAULT_CONFIG_PATH

    def load(self) -> AgentConfig:
        if not self.path.exists():
            initial_url = os.environ.get("ANDROID_IP_WEBCAM_URL", "").strip()
            if initial_url:
                try:
                    initial_url = validate_camera_url(initial_url)
                except ValueError:
                    initial_url = ""
            return AgentConfig(camera_url=initial_url)

        try:
            payload = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"Could not read edge-agent config: {exc}") from exc
        if not isinstance(payload, dict):
            raise ValueError("Edge-agent config must be a JSON object")
        url = payload.get("camera_url", "")
        if not isinstance(url, str):
            raise ValueError("camera_url in edge-agent config must be a string")
        return AgentConfig(camera_url=validate_camera_url(url) if url else "")

    def save_camera_url(self, camera_url: str) -> AgentConfig:
        normalized_url = validate_camera_url(camera_url)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        content = json.dumps({"camera_url": normalized_url}, indent=2) + "\n"
        temporary_path: Path | None = None
        try:
            with tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=self.path.parent,
                prefix=f".{self.path.name}.",
                suffix=".tmp",
                delete=False,
            ) as temporary_file:
                temporary_file.write(content)
                temporary_path = Path(temporary_file.name)
            try:
                temporary_path.chmod(0o600)
            except OSError:
                pass
            os.replace(temporary_path, self.path)
        finally:
            if temporary_path is not None and temporary_path.exists():
                temporary_path.unlink()
        return AgentConfig(camera_url=normalized_url)
