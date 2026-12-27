"""Sensor entities for real-time signal, aspect ratio, slot, preset, metering, and diagnostics."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory, UnitOfFrequency, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import (
    TOPIC_CAPTURE_INPUTS,
    TOPIC_CAPTURE_SELECTION,
    TOPIC_DATA_METERING,
    TOPIC_DIAG_BLACKBARS,
    TOPIC_DIAG_STATS,
    TOPIC_DISPLAY,
    TOPIC_GPU,
    TOPIC_RELEASE_IDENTITY,
    TOPIC_RENDER,
    TOPIC_SCREEN_PRESETS,
    TOPIC_SETTING_SLOTS,
    TOPIC_SIGNAL_ASPECT_RATIO,
    TOPIC_SIGNAL_CONTENT,
    TOPIC_SYSTEM,
    TOPIC_UPDATE,
    TRANSFER_LABELS,
)
from .coordinator import VoidVideoCoordinator, format_signal_mode
from .entity import VoidVideoEntity
from .protocol import format_aspect_ratio_label


@dataclass(frozen=True, kw_only=True)
class VoidVideoSensorDescription(SensorEntityDescription):
    """Describe a VoidVideo sensor bound to bus topics."""

    topics: tuple[str, ...]
    value_fn: Callable[[VoidVideoCoordinator], Any]
    attrs_fn: Callable[[VoidVideoCoordinator], dict[str, Any]] | None = None


def _signal_resolution(c: VoidVideoCoordinator) -> str | None:
    content = c.get_topic(TOPIC_SIGNAL_CONTENT)
    if not isinstance(content, Mapping):
        return None
    w, h = content.get("frame_width"), content.get("frame_height")
    if isinstance(w, int) and isinstance(h, int) and w > 0 and h > 0:
        return f"{w}x{h}"
    return None


def _signal_content_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    content = c.get_topic(TOPIC_SIGNAL_CONTENT)
    if not isinstance(content, Mapping):
        return {}
    return {
        "frame_width": content.get("frame_width"),
        "frame_height": content.get("frame_height"),
        "frame_rate": content.get("frame_rate"),
        "eotf_type": content.get("eotf_type"),
        "lldv_active": content.get("lldv_active"),
        "source_primaries": content.get("source_primaries"),
        "target_primaries": content.get("target_primaries"),
        "source_peak_nits": content.get("source_peak_nits"),
        "target_peak_nits": content.get("target_peak_nits"),
    }


def _detected_aspect(c: VoidVideoCoordinator) -> float | None:
    aspect = c.get_topic(TOPIC_SIGNAL_ASPECT_RATIO)
    if not isinstance(aspect, Mapping) or not aspect.get("snap_value_valid"):
        return None
    val = aspect.get("snap_aspect_ratio")
    return round(float(val), 3) if isinstance(val, (int, float)) and val > 0 else None


def _measured_aspect(c: VoidVideoCoordinator) -> float | None:
    aspect = c.get_topic(TOPIC_SIGNAL_ASPECT_RATIO)
    if not isinstance(aspect, Mapping) or not aspect.get("measured_value_valid"):
        return None
    val = aspect.get("measured_aspect_ratio")
    return round(float(val), 3) if isinstance(val, (int, float)) and val > 0 else None


def _aspect_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    attrs: dict[str, Any] = {}
    aspect = c.get_topic(TOPIC_SIGNAL_ASPECT_RATIO)
    if isinstance(aspect, Mapping):
        attrs.update(
            {
                "measured_aspect_ratio": aspect.get("measured_aspect_ratio"),
                "previous_snap_aspect_ratio": aspect.get("snap_aspect_ratio_old"),
                "snap_value_valid": aspect.get("snap_value_valid"),
                "measured_value_valid": aspect.get("measured_value_valid"),
                "locked": bool(aspect.get("locked")),
                "frame_width": aspect.get("frame_width"),
                "frame_height": aspect.get("frame_height"),
            }
        )
    bars = c.get_topic(TOPIC_DIAG_BLACKBARS)
    if isinstance(bars, Mapping):
        attrs.update(
            {
                "crop_top": bars.get("top"),
                "crop_bottom": bars.get("bottom"),
                "crop_left": bars.get("left"),
                "crop_right": bars.get("right"),
                "content_width": bars.get("content_width"),
                "content_height": bars.get("content_height"),
            }
        )
    return attrs


def _active_slot(c: VoidVideoCoordinator) -> str | None:
    state = c.get_topic(TOPIC_SETTING_SLOTS)
    if not isinstance(state, Mapping):
        return None
    active = state.get("active_slot")
    if not isinstance(active, int):
        return None
    for summary in state.get("slots", []):
        if isinstance(summary, Mapping) and summary.get("slot") == active:
            name = str(summary.get("name") or "").strip()
            return f"Slot {active} ({name})" if name else f"Slot {active}"
    return f"Slot {active}"


def _active_slot_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    state = c.get_topic(TOPIC_SETTING_SLOTS)
    if not isinstance(state, Mapping):
        return {}
    active = state.get("active_slot")
    attrs: dict[str, Any] = {
        "slot": active,
        "populated": state.get("populated", []),
    }
    for summary in state.get("slots", []):
        if isinstance(summary, Mapping) and summary.get("slot") == active:
            attrs.update(
                {
                    "name": summary.get("name", ""),
                    "upscaler": summary.get("upscaler", ""),
                    "frame_mixer": summary.get("frame_mixer", ""),
                    "tone_mapper": summary.get("tone_mapper", ""),
                    "hdr_primaries": summary.get("hdr_primaries", ""),
                    "sdr_primaries": summary.get("sdr_primaries", ""),
                }
            )
            break
    return attrs


def _active_preset(c: VoidVideoCoordinator) -> str | None:
    state = c.get_topic(TOPIC_SCREEN_PRESETS)
    if not isinstance(state, Mapping):
        return None
    current = state.get("current")
    if isinstance(current, Mapping) and current.get("name"):
        return str(current["name"])
    selected = state.get("selected_id")
    return str(selected) if selected else None


def _active_preset_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    state = c.get_topic(TOPIC_SCREEN_PRESETS)
    if not isinstance(state, Mapping):
        return {}
    return {
        "preset_id": state.get("selected_id"),
        "preset_count": len(state.get("presets", []))
        if isinstance(state.get("presets"), list)
        else 0,
    }


def _active_capture_input(c: VoidVideoCoordinator) -> str | None:
    selected = c.get_field(TOPIC_CAPTURE_SELECTION, "selected")
    if not isinstance(selected, str) or not selected:
        return None
    inputs = c.get_topic(TOPIC_CAPTURE_INPUTS)
    if isinstance(inputs, list):
        for item in inputs:
            if isinstance(item, Mapping) and (
                item.get("id") == selected or item.get("name") == selected
            ):
                label = item.get("display_name") or item.get("name")
                if isinstance(label, str) and label:
                    return label
    return selected


def _active_capture_input_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    if c.get_topic(TOPIC_CAPTURE_SELECTION) is None:
        return {}
    return {
        "input_id": c.get_field(TOPIC_CAPTURE_SELECTION, "selected"),
        "switching": c.get_field(TOPIC_CAPTURE_SELECTION, "switching"),
        "message": c.get_field(TOPIC_CAPTURE_SELECTION, "message"),
    }


def _output_mode(c: VoidVideoCoordinator) -> str | None:
    display = c.get_topic(TOPIC_DISPLAY)
    if not isinstance(display, Mapping):
        return None
    mode = display.get("current_mode")
    if not isinstance(mode, Mapping):
        return None
    w, h, hz = mode.get("width"), mode.get("height"), mode.get("refresh_rate")
    if isinstance(w, int) and isinstance(h, int) and isinstance(hz, (int, float)):
        return f"{w}x{h} @ {hz:.3f} Hz"
    return None


def _output_mode_attrs(c: VoidVideoCoordinator) -> dict[str, Any]:
    display = c.get_topic(TOPIC_DISPLAY)
    if not isinstance(display, Mapping):
        return {}
    mode = display.get("current_mode")
    attrs: dict[str, Any] = {
        "display_name": display.get("name"),
        "hdr_enabled": display.get("hdr_enabled"),
        "hdr_supported": display.get("hdr_supported"),
    }
    if isinstance(mode, Mapping):
        attrs.update(
            {
                "width": mode.get("width"),
                "height": mode.get("height"),
                "refresh_rate": mode.get("refresh_rate"),
            }
        )
    return attrs


def _output_refresh(c: VoidVideoCoordinator) -> float | None:
    display = c.get_topic(TOPIC_DISPLAY)
    if not isinstance(display, Mapping):
        return None
    mode = display.get("current_mode")
    if isinstance(mode, Mapping) and isinstance(mode.get("refresh_rate"), (int, float)):
        return round(float(mode["refresh_rate"]), 3)
    return None


def _metering_value(c: VoidVideoCoordinator, field: str) -> float | None:
    m = c.get_topic(TOPIC_DATA_METERING)
    if not isinstance(m, Mapping) or not m.get("valid"):
        return None
    temporal = m.get("temporal")
    if isinstance(temporal, Mapping) and isinstance(temporal.get(field), (int, float)):
        return round(float(temporal[field]), 2)
    raw = m.get("raw")
    if isinstance(raw, Mapping) and isinstance(raw.get(field), (int, float)):
        return round(float(raw[field]), 2)
    return None


def _transfer_label(c: VoidVideoCoordinator, field: str) -> str | None:
    val = c.get_field(TOPIC_RENDER, field)
    if isinstance(val, str) and val:
        return TRANSFER_LABELS.get(val, val)
    return None


def _round_stat(c: VoidVideoCoordinator, field: str, digits: int = 2) -> float | None:
    val = c.get_field(TOPIC_DIAG_STATS, field)
    return round(float(val), digits) if isinstance(val, (int, float)) else None


def _int_stat(c: VoidVideoCoordinator, field: str) -> int | None:
    val = c.get_field(TOPIC_DIAG_STATS, field)
    if isinstance(val, bool):
        return None
    if isinstance(val, int):
        return val
    if isinstance(val, str):
        try:
            return int(val)
        except ValueError:
            return None
    return None


SENSORS: tuple[VoidVideoSensorDescription, ...] = (
    VoidVideoSensorDescription(
        key="signal_format",
        name="Signal format",
        icon="mdi:television-shimmer",
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=lambda c: format_signal_mode(c.get_topic(TOPIC_SIGNAL_CONTENT)),
        attrs_fn=_signal_content_attrs,
    ),
    VoidVideoSensorDescription(
        key="signal_resolution",
        name="Signal resolution",
        icon="mdi:monitor-screenshot",
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=_signal_resolution,
        attrs_fn=_signal_content_attrs,
    ),
    VoidVideoSensorDescription(
        key="signal_frame_rate",
        name="Signal frame rate",
        icon="mdi:speedometer",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=lambda c: (
            round(float(v), 3)
            if isinstance(v := c.get_field(TOPIC_SIGNAL_CONTENT, "frame_rate"), (int, float))
            and v > 0
            else None
        ),
    ),
    VoidVideoSensorDescription(
        key="signal_peak_nits",
        name="Signal peak luminance",
        icon="mdi:brightness-6",
        native_unit_of_measurement="nits",
        state_class=SensorStateClass.MEASUREMENT,
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=lambda c: (
            round(float(v), 1)
            if isinstance(v := c.get_field(TOPIC_SIGNAL_CONTENT, "source_peak_nits"), (int, float))
            and v > 0
            else None
        ),
    ),
    VoidVideoSensorDescription(
        key="detected_aspect_ratio",
        name="Detected aspect ratio",
        icon="mdi:aspect-ratio",
        state_class=SensorStateClass.MEASUREMENT,
        topics=(TOPIC_SIGNAL_ASPECT_RATIO, TOPIC_DIAG_BLACKBARS),
        value_fn=_detected_aspect,
        attrs_fn=_aspect_attrs,
    ),
    VoidVideoSensorDescription(
        key="aspect_ratio_label",
        name="Aspect ratio",
        icon="mdi:crop-landscape",
        topics=(TOPIC_SIGNAL_ASPECT_RATIO,),
        value_fn=lambda c: format_aspect_ratio_label(_detected_aspect(c)),
        attrs_fn=_aspect_attrs,
    ),
    VoidVideoSensorDescription(
        key="measured_aspect_ratio",
        name="Measured aspect ratio",
        icon="mdi:ruler",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        topics=(TOPIC_SIGNAL_ASPECT_RATIO,),
        value_fn=_measured_aspect,
    ),
    VoidVideoSensorDescription(
        key="active_setting_slot",
        name="Active setting slot",
        icon="mdi:tune-variant",
        topics=(TOPIC_SETTING_SLOTS,),
        value_fn=_active_slot,
        attrs_fn=_active_slot_attrs,
    ),
    VoidVideoSensorDescription(
        key="active_screen_preset",
        name="Active screen preset",
        icon="mdi:projector-screen-outline",
        topics=(TOPIC_SCREEN_PRESETS,),
        value_fn=_active_preset,
        attrs_fn=_active_preset_attrs,
    ),
    VoidVideoSensorDescription(
        key="active_capture_input",
        name="Active capture input",
        icon="mdi:video-input-hdmi",
        topics=(TOPIC_CAPTURE_SELECTION, TOPIC_CAPTURE_INPUTS),
        value_fn=_active_capture_input,
        attrs_fn=_active_capture_input_attrs,
    ),
    VoidVideoSensorDescription(
        key="output_display_mode",
        name="Output display mode",
        icon="mdi:monitor",
        topics=(TOPIC_DISPLAY,),
        value_fn=_output_mode,
        attrs_fn=_output_mode_attrs,
    ),
    VoidVideoSensorDescription(
        key="output_refresh_rate",
        name="Output refresh rate",
        icon="mdi:refresh",
        native_unit_of_measurement=UnitOfFrequency.HERTZ,
        state_class=SensorStateClass.MEASUREMENT,
        topics=(TOPIC_DISPLAY,),
        value_fn=_output_refresh,
    ),
    VoidVideoSensorDescription(
        key="display_lut_status",
        name="Display LUT status",
        icon="mdi:palette-advanced",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_RENDER,),
        value_fn=lambda c: c.get_field(TOPIC_RENDER, "display_lut_status"),
    ),
    VoidVideoSensorDescription(
        key="source_transfer",
        name="Source transfer",
        icon="mdi:sine-wave",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_RENDER,),
        value_fn=lambda c: _transfer_label(c, "source_transfer"),
    ),
    VoidVideoSensorDescription(
        key="target_transfer",
        name="Target transfer",
        icon="mdi:sine-wave",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_RENDER,),
        value_fn=lambda c: _transfer_label(c, "target_transfer"),
    ),
    # Real-time HDR metering sensors (opt-in for dynamic iris / bias-lighting automations).
    VoidVideoSensorDescription(
        key="metering_peak_nits",
        name="Scene peak luminance",
        icon="mdi:white-balance-sunny",
        native_unit_of_measurement="nits",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        topics=(TOPIC_DATA_METERING,),
        value_fn=lambda c: _metering_value(c, "peak"),
    ),
    VoidVideoSensorDescription(
        key="metering_avg_nits",
        name="Scene average luminance",
        icon="mdi:brightness-medium",
        native_unit_of_measurement="nits",
        state_class=SensorStateClass.MEASUREMENT,
        entity_registry_enabled_default=False,
        topics=(TOPIC_DATA_METERING,),
        value_fn=lambda c: _metering_value(c, "avg"),
    ),
    # Diagnostic performance & hardware sensors.
    VoidVideoSensorDescription(
        key="render_fps",
        name="Render FPS",
        icon="mdi:gauge",
        native_unit_of_measurement="fps",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DIAG_STATS,),
        value_fn=lambda c: _round_stat(c, "render_fps", 2),
    ),
    VoidVideoSensorDescription(
        key="input_fps",
        name="Input FPS",
        icon="mdi:gauge-low",
        native_unit_of_measurement="fps",
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DIAG_STATS,),
        value_fn=lambda c: _round_stat(c, "input_fps", 2),
    ),
    VoidVideoSensorDescription(
        key="dropped_frames",
        name="Dropped frames",
        icon="mdi:alert-circle-outline",
        state_class=SensorStateClass.TOTAL_INCREASING,
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DIAG_STATS,),
        value_fn=lambda c: _int_stat(c, "dropped_frames"),
    ),
    VoidVideoSensorDescription(
        key="render_latency_ms",
        name="Render latency",
        icon="mdi:timer-outline",
        native_unit_of_measurement=UnitOfTime.MILLISECONDS,
        state_class=SensorStateClass.MEASUREMENT,
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DIAG_STATS,),
        value_fn=lambda c: _round_stat(c, "latency_ms", 2),
    ),
    VoidVideoSensorDescription(
        key="gpu_name",
        name="GPU",
        icon="mdi:expansion-card",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_GPU,),
        value_fn=lambda c: c.get_field(TOPIC_GPU, "device_name"),
        attrs_fn=lambda c: (
            {
                "driver_version": c.get_field(TOPIC_GPU, "driver_version"),
                "vram_mb": c.get_field(TOPIC_GPU, "vram_mb"),
                "vulkan_api_version": c.get_field(TOPIC_GPU, "vulkan_api_version"),
            }
            if c.get_topic(TOPIC_GPU) is not None
            else {}
        ),
    ),
    VoidVideoSensorDescription(
        key="software_version",
        name="Software version",
        icon="mdi:information-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_SYSTEM, TOPIC_UPDATE, TOPIC_RELEASE_IDENTITY),
        value_fn=lambda c: c.get_field(TOPIC_SYSTEM, "version"),
        attrs_fn=lambda c: (
            {
                "build_date": c.get_field(TOPIC_SYSTEM, "build_date"),
                "channel": c.get_field(TOPIC_UPDATE, "channel"),
                "channel_level": c.get_field(TOPIC_UPDATE, "channel_level"),
                "manifest_id": c.get_field(TOPIC_RELEASE_IDENTITY, "manifest_id"),
                "os": c.get_field(TOPIC_SYSTEM, "os"),
                "cpu": c.get_field(TOPIC_SYSTEM, "cpu"),
            }
            if c.get_topic(TOPIC_SYSTEM) is not None or c.get_topic(TOPIC_UPDATE) is not None
            else {}
        ),
    ),
    VoidVideoSensorDescription(
        key="update_channel",
        name="Update channel",
        icon="mdi:source-branch",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_UPDATE,),
        value_fn=lambda c: c.get_field(TOPIC_UPDATE, "channel"),
    ),
)


class VoidVideoSensor(VoidVideoEntity, SensorEntity):
    """A real-time sensor backed by VoidVideo bus topics."""

    entity_description: VoidVideoSensorDescription

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        description: VoidVideoSensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key, description.topics)
        self.entity_description = description

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn is None:
            return None
        return self.entity_description.attrs_fn(self.coordinator)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo sensors."""
    coordinator = entry.runtime_data
    async_add_entities(VoidVideoSensor(coordinator, desc) for desc in SENSORS)
