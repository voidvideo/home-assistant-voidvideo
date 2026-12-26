"""Select entities for Setting Slots, Screen Presets, Capture Inputs, and core settings."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import (
    SETTING_SLOT_COUNT,
    TOPIC_CAPTURE_INPUTS,
    TOPIC_CAPTURE_SELECTION,
    TOPIC_CONFIG_BLACK_BARS,
    TOPIC_CONFIG_CAPTURE,
    TOPIC_CONFIG_HDR,
    TOPIC_CONFIG_LUT,
    TOPIC_CONFIG_SDR,
    TOPIC_CONFIG_STEREO,
    TOPIC_CONFIG_TONE_MAPPING_SLOT,
    TOPIC_CONFIG_VIDEO,
    TOPIC_CONFIG_ZOOM,
    TOPIC_PLUGINS_CATALOG,
    TOPIC_SCREEN_PRESETS,
    TOPIC_SETTING_SLOTS,
)
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity


class VoidVideoSettingSlotSelect(VoidVideoEntity, SelectEntity):
    """Select active Setting Slot with custom slot names."""

    _attr_name = "Setting slot"
    _attr_icon = "mdi:tune-variant"

    def __init__(self, coordinator: VoidVideoCoordinator) -> None:
        super().__init__(coordinator, "setting_slot", (TOPIC_SETTING_SLOTS,))

    def _slot_map(self) -> list[tuple[int, str]]:
        state = self.coordinator.get_topic(TOPIC_SETTING_SLOTS)
        names: dict[int, str] = {}
        slot_ids: set[int] = set(range(SETTING_SLOT_COUNT))
        if isinstance(state, Mapping):
            active = state.get("active_slot")
            if isinstance(active, int) and not isinstance(active, bool) and active >= 0:
                slot_ids.add(active)
            for item in state.get("populated", []):
                if isinstance(item, int) and not isinstance(item, bool) and item >= 0:
                    slot_ids.add(item)
            for summary in state.get("slots", []):
                if (
                    isinstance(summary, Mapping)
                    and isinstance(summary.get("slot"), int)
                    and not isinstance(summary.get("slot"), bool)
                    and summary["slot"] >= 0
                ):
                    slot_id = summary["slot"]
                    slot_ids.add(slot_id)
                    names[slot_id] = str(summary.get("name") or "").strip()
        result: list[tuple[int, str]] = []
        for slot in sorted(slot_ids):
            custom = names.get(slot, "")
            label = f"Slot {slot} · {custom}" if custom else f"Slot {slot}"
            result.append((slot, label))
        return result

    @property
    def available(self) -> bool:
        return super().available and self.coordinator.get_topic(TOPIC_SETTING_SLOTS) is not None

    @property
    def options(self) -> list[str]:
        return [label for _, label in self._slot_map()]

    @property
    def current_option(self) -> str | None:
        state = self.coordinator.get_topic(TOPIC_SETTING_SLOTS)
        if not isinstance(state, Mapping):
            return None
        active = state.get("active_slot")
        if not isinstance(active, int):
            return None
        for slot, label in self._slot_map():
            if slot == active:
                return label
        return None

    async def async_select_option(self, option: str) -> None:
        for slot, label in self._slot_map():
            if label == option:
                await self.coordinator.async_setting_slot("select", slot)
                return
        raise HomeAssistantError(f"Unknown setting slot option: {option}")


class VoidVideoScreenPresetSelect(VoidVideoEntity, SelectEntity):
    """Select active Screen Preset."""

    _attr_name = "Screen preset"
    _attr_icon = "mdi:projector-screen-outline"

    def __init__(self, coordinator: VoidVideoCoordinator) -> None:
        super().__init__(coordinator, "screen_preset", (TOPIC_SCREEN_PRESETS,))

    def _presets(self) -> list[tuple[str, str]]:
        state = self.coordinator.get_topic(TOPIC_SCREEN_PRESETS)
        if not isinstance(state, Mapping):
            return []
        raw = state.get("presets")
        if not isinstance(raw, list):
            return []
        result: list[tuple[str, str]] = []
        for item in raw:
            if isinstance(item, Mapping) and isinstance(item.get("id"), str):
                pid = item["id"]
                name = str(item.get("name") or pid)
                result.append((pid, name))
        return result

    @property
    def available(self) -> bool:
        return super().available and bool(self._presets())

    @property
    def options(self) -> list[str]:
        return [name for _, name in self._presets()]

    @property
    def current_option(self) -> str | None:
        state = self.coordinator.get_topic(TOPIC_SCREEN_PRESETS)
        if not isinstance(state, Mapping):
            return None
        selected = state.get("selected_id")
        for pid, name in self._presets():
            if pid == selected:
                return name
        return None

    async def async_select_option(self, option: str) -> None:
        for pid, name in self._presets():
            if name == option or pid == option:
                await self.coordinator.async_select_screen_preset(pid)
                return
        raise HomeAssistantError(f"Unknown screen preset: {option}")


class VoidVideoCaptureInputSelect(VoidVideoEntity, SelectEntity):
    """Select active Capture Input."""

    _attr_name = "Capture input"
    _attr_icon = "mdi:video-input-hdmi"

    def __init__(self, coordinator: VoidVideoCoordinator) -> None:
        super().__init__(
            coordinator,
            "capture_input",
            (TOPIC_CAPTURE_INPUTS, TOPIC_CAPTURE_SELECTION, TOPIC_CONFIG_CAPTURE),
        )

    def _inputs(self) -> list[tuple[str, str]]:
        raw = self.coordinator.get_topic(TOPIC_CAPTURE_INPUTS)
        if not isinstance(raw, list):
            return []
        result: list[tuple[str, str]] = []
        for item in raw:
            if not isinstance(item, Mapping):
                continue
            ident = item.get("id") or item.get("name")
            if isinstance(ident, str) and ident:
                label = str(item.get("display_name") or item.get("name") or ident)
                result.append((ident, label))
        return result

    @property
    def available(self) -> bool:
        return super().available and bool(self._inputs())

    @property
    def options(self) -> list[str]:
        return [label for _, label in self._inputs()]

    @property
    def current_option(self) -> str | None:
        selected = self.coordinator.get_field(TOPIC_CAPTURE_SELECTION, "selected")
        if not isinstance(selected, str):
            selected = self.coordinator.get_field(TOPIC_CONFIG_CAPTURE, "input")
        for ident, label in self._inputs():
            if ident == selected or label == selected:
                return label
        return None

    async def async_select_option(self, option: str) -> None:
        for ident, label in self._inputs():
            if label == option or ident == option:
                await self.coordinator.async_patch_setting("capture", {"input": ident})
                return
        raise HomeAssistantError(f"Unknown capture input: {option}")


class VoidVideoPluginSlotSelect(VoidVideoEntity, SelectEntity):
    """Select occupant of an exclusive plugin slot (for example `tone_mapping`)."""

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        key: str,
        name: str,
        icon: str,
        slot_id: str,
        topic: str,
    ) -> None:
        super().__init__(coordinator, key, (topic, TOPIC_PLUGINS_CATALOG))
        self._attr_name = name
        self._attr_icon = icon
        self._slot_id = slot_id
        self._topic = topic

    def _choices(self) -> list[tuple[str, str]]:
        raw = self.coordinator.field_choices(self._topic)
        return [(str(val), label) for val, label in raw if isinstance(val, str)]

    @property
    def available(self) -> bool:
        return super().available and bool(self._choices())

    @property
    def options(self) -> list[str]:
        return [label for _, label in self._choices()]

    @property
    def current_option(self) -> str | None:
        current = self.coordinator.get_topic(self._topic)
        for val, label in self._choices():
            if val == current:
                return label
        return str(current) if isinstance(current, str) and current in self.options else None

    async def async_select_option(self, option: str) -> None:
        for val, label in self._choices():
            if label == option or val == option:
                await self.coordinator.async_select_plugin_slot(self._slot_id, val)
                return
        raise HomeAssistantError(f"Unknown option for {self._slot_id}: {option}")


class VoidVideoDisplayLutGroupSelect(VoidVideoEntity, SelectEntity):
    """Select active Display LUT group."""

    _attr_name = "Display LUT group"
    _attr_icon = "mdi:palette-swatch"

    def __init__(self, coordinator: VoidVideoCoordinator) -> None:
        super().__init__(coordinator, "display_lut_group", (TOPIC_CONFIG_LUT,))

    def _groups(self) -> list[tuple[str, str]]:
        lut = self.coordinator.get_topic(TOPIC_CONFIG_LUT)
        if not isinstance(lut, Mapping):
            return []
        groups = lut.get("groups")
        if not isinstance(groups, list):
            return []
        result: list[tuple[str, str]] = []
        for group in groups:
            if isinstance(group, Mapping) and isinstance(group.get("id"), str):
                gid = group["id"]
                name = str(group.get("name") or gid)
                result.append((gid, name))
        return result

    @property
    def available(self) -> bool:
        return super().available and bool(self._groups())

    @property
    def options(self) -> list[str]:
        return [name for _, name in self._groups()]

    @property
    def current_option(self) -> str | None:
        active = self.coordinator.get_field(TOPIC_CONFIG_LUT, "active_group")
        for gid, name in self._groups():
            if gid == active:
                return name
        return None

    async def async_select_option(self, option: str) -> None:
        for gid, name in self._groups():
            if name == option or gid == option:
                await self.coordinator.async_patch_setting("lut", {"active_group": gid})
                return
        raise HomeAssistantError(f"Unknown Display LUT group: {option}")


@dataclass(frozen=True)
class ConfigSelectSpec:
    """Declarative specification for a choice-backed config field select entity."""

    key: str
    name: str
    icon: str
    topic: str
    field: str
    blocked_by_display_lut: bool = False
    alternate_topics: tuple[str, ...] = ()


CONFIG_SELECTS: tuple[ConfigSelectSpec, ...] = (
    ConfigSelectSpec(
        "upscaler", "Upscaler", "mdi:arrow-expand-all", TOPIC_CONFIG_VIDEO, "upscaler"
    ),
    ConfigSelectSpec(
        "downscaler", "Downscaler", "mdi:arrow-collapse-all", TOPIC_CONFIG_VIDEO, "downscaler"
    ),
    ConfigSelectSpec(
        "frame_mixer", "Frame mixer", "mdi:motion-play-outline", TOPIC_CONFIG_VIDEO, "frame_mixer"
    ),
    ConfigSelectSpec(
        "hdr_tone_mapping_function",
        "HDR tone mapping curve",
        "mdi:chart-bell-curve",
        TOPIC_CONFIG_HDR,
        "tone_mapping_function",
    ),
    ConfigSelectSpec(
        "hdr_output_primaries",
        "HDR output primaries",
        "mdi:palette-outline",
        TOPIC_CONFIG_HDR,
        "output_primaries",
        blocked_by_display_lut=True,
    ),
    ConfigSelectSpec(
        "hdr_output_transfer",
        "HDR output transfer",
        "mdi:sine-wave",
        TOPIC_CONFIG_HDR,
        "output_transfer",
        blocked_by_display_lut=True,
    ),
    ConfigSelectSpec(
        "sdr_output_primaries",
        "SDR output primaries",
        "mdi:palette-outline",
        TOPIC_CONFIG_SDR,
        "output_primaries",
        blocked_by_display_lut=True,
    ),
    ConfigSelectSpec(
        "sdr_output_transfer",
        "SDR output transfer",
        "mdi:sine-wave",
        TOPIC_CONFIG_SDR,
        "output_transfer",
        blocked_by_display_lut=True,
    ),
    ConfigSelectSpec(
        "black_bar_detection_mode",
        "Black bar detection mode",
        "mdi:crop-free",
        TOPIC_CONFIG_BLACK_BARS,
        "detection_mode",
    ),
    ConfigSelectSpec(
        "stereo_input",
        "3D input mode",
        "mdi:video-3d",
        TOPIC_CONFIG_STEREO,
        "stereo_input",
        alternate_topics=(TOPIC_CONFIG_VIDEO,),
    ),
    ConfigSelectSpec(
        "stereo_output",
        "3D output mode",
        "mdi:video-3d-variant",
        TOPIC_CONFIG_STEREO,
        "stereo_output",
        alternate_topics=(TOPIC_CONFIG_VIDEO,),
    ),
    ConfigSelectSpec(
        "zoom_mode", "Cinema zoom mode", "mdi:magnify-plus-outline", TOPIC_CONFIG_ZOOM, "mode"
    ),
)


class VoidVideoConfigSelect(VoidVideoEntity, SelectEntity):
    """Select entity bound to an owner-declared configuration field."""

    def __init__(self, coordinator: VoidVideoCoordinator, spec: ConfigSelectSpec) -> None:
        topics = (spec.topic, *spec.alternate_topics, TOPIC_PLUGINS_CATALOG)
        if spec.blocked_by_display_lut:
            topics = (*topics, TOPIC_CONFIG_LUT)
        super().__init__(coordinator, spec.key, topics)
        self._spec = spec
        self._attr_name = spec.name
        self._attr_icon = spec.icon

    def _active_topic(self) -> str | None:
        for candidate in (self._spec.topic, *self._spec.alternate_topics):
            record = self.coordinator.get_topic(candidate)
            if isinstance(record, Mapping) and self._spec.field in record:
                return candidate
        return None

    def _choices(self) -> list[tuple[Any, str]]:
        topic = self._active_topic()
        if topic is None:
            return []
        return self.coordinator.field_choices(topic, self._spec.field)

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        topic = self._active_topic()
        if topic is None:
            return False
        availability = self.coordinator.field_availability(topic, self._spec.field)
        if availability is not None and availability.get("status") != "ready":
            return False
        if self._spec.blocked_by_display_lut and self.coordinator.get_field(
            TOPIC_CONFIG_LUT, "enabled", False
        ):
            return False
        choices = self._choices()
        if not choices:
            return False
        if self._spec.key == "hdr_tone_mapping_function":
            current = self.coordinator.get_field(topic, self._spec.field)
            if isinstance(current, str) and current not in {val for val, _ in choices}:
                return False
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        topic = self._active_topic()
        if topic is None:
            return {}
        availability = self.coordinator.field_availability(topic, self._spec.field)
        if availability is None:
            return {}
        attrs: dict[str, Any] = {"availability_status": availability.get("status")}
        if availability.get("reason"):
            attrs["availability_reason"] = availability["reason"]
        if availability.get("dependency"):
            attrs["availability_dependency"] = availability["dependency"]
        return attrs

    @property
    def options(self) -> list[str]:
        return [label for _, label in self._choices()]

    @property
    def current_option(self) -> str | None:
        topic = self._active_topic()
        if topic is None:
            return None
        current = self.coordinator.get_field(topic, self._spec.field)
        for val, label in self._choices():
            if val == current:
                return label
        return None

    async def async_select_option(self, option: str) -> None:
        topic = self._active_topic()
        if topic is None:
            raise HomeAssistantError(f"{self._spec.name} is not offered by this processor")
        for val, label in self._choices():
            if label == option or str(val) == option:
                section = topic.removeprefix("config/")
                await self.coordinator.async_patch_setting(section, {self._spec.field: val})
                return
        raise HomeAssistantError(f"Unknown option '{option}' for {self._spec.name}")


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo select entities."""
    coordinator = entry.runtime_data
    entities: list[SelectEntity] = [
        VoidVideoSettingSlotSelect(coordinator),
        VoidVideoScreenPresetSelect(coordinator),
        VoidVideoCaptureInputSelect(coordinator),
        VoidVideoPluginSlotSelect(
            coordinator,
            key="tone_mapper",
            name="Tone mapper",
            icon="mdi:hdr",
            slot_id="tone_mapping",
            topic=TOPIC_CONFIG_TONE_MAPPING_SLOT,
        ),
        VoidVideoDisplayLutGroupSelect(coordinator),
        *(VoidVideoConfigSelect(coordinator, spec) for spec in CONFIG_SELECTS),
    ]
    async_add_entities(entities)
