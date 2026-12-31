"""Load validated settings without opening devices or connecting to a server."""

from pathlib import Path
from typing import Literal
from urllib.parse import urlsplit

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

from shared.paths import CONFIG_ROOT, PROJECT_ROOT


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="GF_",
        env_file=CONFIG_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        frozen=True,
    )

    environment: Literal["development", "test", "production"] = "development"
    server_url: str = "ws://127.0.0.1:8000/ws"
    window_width: int = Field(default=1280, ge=640, le=3840)
    window_height: int = Field(default=720, ge=360, le=2160)
    render_fps: int = Field(default=60, ge=15, le=240)
    camera_index: int = Field(default=0, ge=0)
    camera_width: int = Field(default=640, ge=320, le=1920)
    camera_height: int = Field(default=480, ge=240, le=1080)
    camera_fps: int = Field(default=30, ge=5, le=60)
    camera_backend: Literal["auto", "dshow", "msmf"] = "auto"
    preview_mirror: bool = True
    detection_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    presence_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    tracking_confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    hand_model_path: Path = Path("assets/models/hand_landmarker.task")
    gesture_confidence: float = Field(default=0.78, ge=0.5, le=1.0)
    gesture_stable_ms: int = Field(default=90, ge=30, le=500)
    gesture_motion_stable_ms: int = Field(default=30, ge=20, le=250)
    gesture_special_stable_ms: int = Field(default=180, ge=90, le=1000)
    gesture_release_ms: int = Field(default=140, ge=60, le=1000)
    gesture_history_ms: int = Field(default=180, ge=100, le=400)
    gesture_track_timeout_ms: int = Field(default=250, ge=100, le=1000)
    gesture_raised_y: float = Field(default=0.35, ge=0.15, le=0.6)
    gesture_forward_speed: float = Field(default=1.5, ge=0.3, le=8.0)
    gesture_backward_speed: float = Field(default=1.3, ge=0.3, le=8.0)
    gesture_upward_speed: float = Field(default=4.0, ge=1.0, le=20.0)
    gesture_global_cooldown_ms: int = Field(default=180, ge=0, le=2000)
    gesture_punch_cooldown_ms: int = Field(default=450, ge=100, le=5000)
    gesture_heavy_cooldown_ms: int = Field(default=900, ge=100, le=5000)
    gesture_uppercut_cooldown_ms: int = Field(default=750, ge=100, le=5000)
    gesture_dodge_cooldown_ms: int = Field(default=800, ge=100, le=5000)
    gesture_special_cooldown_ms: int = Field(default=2500, ge=100, le=10000)
    max_hp: int = Field(default=100, ge=10, le=1000)
    max_energy: int = Field(default=100, ge=10, le=1000)
    start_energy: int = Field(default=50, ge=0, le=1000)
    energy_regen: float = Field(default=7.0, ge=0, le=100)
    punch_damage: int = Field(default=10, ge=1, le=100)
    heavy_damage: int = Field(default=20, ge=1, le=100)
    uppercut_damage: int = Field(default=15, ge=1, le=100)
    special_damage: int = Field(default=30, ge=1, le=200)
    block_multiplier: float = Field(default=0.25, ge=0, le=1)
    special_cost: int = Field(default=50, ge=0, le=1000)
    round_seconds: int = Field(default=90, ge=5, le=600)
    input_timeout_ms: int = Field(default=350, ge=150, le=1000)
    combat_punch_cooldown_ms: int = Field(default=450, ge=100, le=5000)
    combat_heavy_cooldown_ms: int = Field(default=900, ge=100, le=5000)
    combat_uppercut_cooldown_ms: int = Field(default=750, ge=100, le=5000)
    combat_dodge_cooldown_ms: int = Field(default=800, ge=100, le=5000)
    combat_special_cooldown_ms: int = Field(default=2500, ge=100, le=10000)
    max_rooms: int = Field(default=100, ge=1, le=1000)
    max_connections_per_ip: int = Field(default=8, ge=2, le=100)
    reconnect_grace_seconds: float = Field(default=15.0, ge=1, le=120)
    room_idle_seconds: int = Field(default=300, ge=30, le=3600)
    match_start_seconds: float = Field(default=3.0, ge=0, le=10)
    matchmaking_timeout_seconds: int = Field(default=120, ge=10, le=600)
    ws_allowed_origins: list[str] = []
    allowed_hosts: list[str] = ["*"]
    metrics_token: SecretStr = SecretStr("")
    server_bind_host: str = "127.0.0.1"
    server_port: int = Field(default=8000, ge=1, le=65535)
    forwarded_allow_ips: str = "127.0.0.1"
    cors_origins: list[str] = ["http://localhost:8000", "http://127.0.0.1:8000"]

    @field_validator("server_url")
    @classmethod
    def validate_server_url(cls, value: str) -> str:
        parsed = urlsplit(value)
        if parsed.scheme not in {"ws", "wss"} or not parsed.hostname:
            raise ValueError("server_url must be a ws:// or wss:// URL with a host")
        if parsed.username or parsed.password or parsed.fragment:
            raise ValueError("server_url must not contain credentials or a fragment")
        try:
            _ = parsed.port
        except ValueError as exc:
            raise ValueError("server_url has an invalid port") from exc
        return value

    @field_validator("hand_model_path")
    @classmethod
    def resolve_model_path(cls, value: Path) -> Path:
        return value if value.is_absolute() else PROJECT_ROOT / value
