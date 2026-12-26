"""Constants for the VoidVideo Home Assistant integration."""

from __future__ import annotations

from homeassistant.const import Platform

DOMAIN = "voidvideo"
MANUFACTURER = "VoidVideo"
DEFAULT_NAME = "VoidVideo"
DEFAULT_PORT = 9100

CONF_USE_TLS = "use_tls"
CONF_API_TOKEN = "api_token"
CONF_TELEMETRY_INTERVAL = "telemetry_interval"
CONF_EMIT_SCENE_EVENTS = "emit_scene_events"

# Server-side WebSocket topic subscription patterns used by Home Assistant.
WS_SUBSCRIPTION_TOPICS: tuple[str, ...] = (
    "state/*",
    "config/*",
    "plugins/catalog",
    "diagnostics/blackbars",
    "diagnostics/stats",
    "data/metering",
    "ui/toast",
    "event/*",
)

DEFAULT_TELEMETRY_INTERVAL = 1.0
MIN_TELEMETRY_INTERVAL = 0.25
MAX_TELEMETRY_INTERVAL = 10.0
DEFAULT_EMIT_SCENE_EVENTS = False

EVENT_VOIDVIDEO = "voidvideo_event"

PLATFORMS: list[Platform] = [
    Platform.BINARY_SENSOR,
    Platform.SENSOR,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.BUTTON,
    Platform.REMOTE,
]

# High-frequency per-frame telemetry topics throttled by `telemetry_interval`.
THROTTLED_TOPICS: frozenset[str] = frozenset(
    {
        "diagnostics/stats",
        "diagnostics/blackbars",
        "diagnostics/histogram",
        "diagnostics/gpu_passes",
        "diagnostics/shaders",
        "data/metering",
    }
)

# Bus topics whose state changes represent real-time automation triggers.
TOPIC_SIGNAL_PRESENT = "state/signal/present"
TOPIC_SIGNAL_CONTENT = "state/signal/content"
TOPIC_SIGNAL_ASPECT_RATIO = "state/signal/aspect_ratio"
TOPIC_SIGNAL_SCENE_CHANGE = "state/signal/scene_change"
TOPIC_DISPLAY = "state/display"
TOPIC_DISPLAY_STEREO = "state/display/stereo"
TOPIC_RENDER = "state/render"
TOPIC_CAPTURE_STATUS = "state/capture/status"
TOPIC_CAPTURE_SELECTION = "state/capture/selection"
TOPIC_CAPTURE_INPUTS = "state/capture/inputs"
TOPIC_SCREEN_PRESETS = "state/screen_presets"
TOPIC_SETTING_SLOTS = "state/setting_slots"
TOPIC_SYSTEM = "state/system"
TOPIC_SYSTEM_POWER = "state/system/power"
TOPIC_GPU = "state/gpu"
TOPIC_RELEASE_IDENTITY = "state/release/identity"
TOPIC_UPDATE = "state/update"
TOPIC_LICENSE = "state/license"
TOPIC_DEVICE_HASH = "state/device/hash"
TOPIC_PLUGINS_CATALOG = "plugins/catalog"
TOPIC_UI_TOAST = "ui/toast"
TOPIC_EVENT_CAPTURE = "event/capture"
TOPIC_EVENT_DISPLAY_OP = "event/display/operation"
TOPIC_DIAG_STATS = "diagnostics/stats"
TOPIC_DIAG_BLACKBARS = "diagnostics/blackbars"
TOPIC_DATA_METERING = "data/metering"

TOPIC_CONFIG_VIDEO = "config/video"
TOPIC_CONFIG_COLOR = "config/color"
TOPIC_CONFIG_HDR = "config/hdr"
TOPIC_CONFIG_SDR = "config/sdr"
TOPIC_CONFIG_DISPLAY = "config/display"
TOPIC_CONFIG_LUT = "config/lut"
TOPIC_CONFIG_BLACK_BARS = "config/black_bars"
TOPIC_CONFIG_STEREO = "config/stereo"
TOPIC_CONFIG_CAPTURE = "config/capture"
TOPIC_CONFIG_ZOOM = "config/zoom"
TOPIC_CONFIG_TONE_MAPPING_SLOT = "config/plugins/slots/tone_mapping/selected"

# state/signal/content.eotf_type semantic enum labels.
EOTF_LABELS: dict[str, str] = {
    "sdr": "SDR",
    "hlg": "HLG",
    "pq": "HDR10 (PQ)",
    "unknown": "Unknown",
}

# state/render.source_transfer & target_transfer semantic enum labels.
TRANSFER_LABELS: dict[str, str] = {
    "unknown": "Unknown",
    "bt1886": "BT.1886",
    "srgb": "sRGB",
    "linear": "Linear",
    "gamma18": "Gamma 1.8",
    "gamma20": "Gamma 2.0",
    "gamma22": "Gamma 2.2",
    "gamma24": "Gamma 2.4",
    "gamma26": "Gamma 2.6",
    "gamma28": "Gamma 2.8",
    "prophoto": "ProPhoto",
    "st428": "ST.428",
    "pq": "PQ (HDR10)",
    "hlg": "HLG",
    "v_log": "V-Log",
    "s_log1": "S-Log1",
    "s_log2": "S-Log2",
    "scrgb": "scRGB",
}

SETTING_SLOT_COUNT = 10
MAX_SLOT_NAME_LENGTH = 32
