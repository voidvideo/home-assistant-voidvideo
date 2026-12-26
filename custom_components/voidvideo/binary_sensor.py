"""Binary sensor entities for VoidVideo real-time state."""

from __future__ import annotations

from collections.abc import Callable, Mapping
from dataclasses import dataclass
from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
    BinarySensorEntityDescription,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import (
    TOPIC_DIAG_STATS,
    TOPIC_DISPLAY,
    TOPIC_DISPLAY_STEREO,
    TOPIC_LICENSE,
    TOPIC_RENDER,
    TOPIC_SIGNAL_ASPECT_RATIO,
    TOPIC_SIGNAL_CONTENT,
    TOPIC_SIGNAL_PRESENT,
    TOPIC_UPDATE,
)
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity


@dataclass(frozen=True, kw_only=True)
class VoidVideoBinarySensorDescription(BinarySensorEntityDescription):
    """Describe a VoidVideo binary sensor bound to bus topics."""

    topics: tuple[str, ...]
    value_fn: Callable[[VoidVideoCoordinator], bool | None]


def _signal_present(c: VoidVideoCoordinator) -> bool | None:
    explicit = c.get_topic(TOPIC_SIGNAL_PRESENT)
    if isinstance(explicit, bool):
        return explicit
    return c.get_topic(TOPIC_SIGNAL_CONTENT) is not None


def _hdr_active(c: VoidVideoCoordinator) -> bool:
    content = c.get_topic(TOPIC_SIGNAL_CONTENT)
    if not isinstance(content, Mapping):
        return False
    if content.get("lldv_active"):
        return True
    eotf = content.get("eotf_type")
    return isinstance(eotf, int) and eotf > 0


def _lldv_active(c: VoidVideoCoordinator) -> bool:
    content = c.get_topic(TOPIC_SIGNAL_CONTENT)
    return bool(isinstance(content, Mapping) and content.get("lldv_active"))


def _aspect_locked(c: VoidVideoCoordinator) -> bool | None:
    aspect = c.get_topic(TOPIC_SIGNAL_ASPECT_RATIO)
    if not isinstance(aspect, Mapping):
        return False
    return bool(aspect.get("locked"))


def _update_available(c: VoidVideoCoordinator) -> bool | None:
    upd = c.get_topic(TOPIC_UPDATE)
    if not isinstance(upd, Mapping):
        return None
    if upd.get("update_pending"):
        return True
    available = upd.get("available_updates")
    if isinstance(available, str):
        return available.isdigit() and int(available) > 0
    if isinstance(available, int):
        return available > 0
    return bool(isinstance(available, list) and len(available) > 0)


BINARY_SENSORS: tuple[VoidVideoBinarySensorDescription, ...] = (
    VoidVideoBinarySensorDescription(
        key="signal_present",
        name="Signal present",
        device_class=BinarySensorDeviceClass.CONNECTIVITY,
        icon="mdi:video-input-hdmi",
        topics=(TOPIC_SIGNAL_PRESENT, TOPIC_SIGNAL_CONTENT),
        value_fn=_signal_present,
    ),
    VoidVideoBinarySensorDescription(
        key="hdr_active",
        name="HDR active",
        icon="mdi:hdr",
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=_hdr_active,
    ),
    VoidVideoBinarySensorDescription(
        key="lldv_active",
        name="Dolby Vision (LLDV) active",
        icon="mdi:dolby",
        topics=(TOPIC_SIGNAL_CONTENT,),
        value_fn=_lldv_active,
    ),
    VoidVideoBinarySensorDescription(
        key="aspect_ratio_locked",
        name="Aspect ratio locked",
        icon="mdi:aspect-ratio",
        topics=(TOPIC_SIGNAL_ASPECT_RATIO,),
        value_fn=_aspect_locked,
    ),
    VoidVideoBinarySensorDescription(
        key="display_lut_active",
        name="Display LUT active",
        icon="mdi:palette-advanced",
        topics=(TOPIC_RENDER,),
        value_fn=lambda c: bool(c.get_field(TOPIC_RENDER, "display_lut_active", False)),
    ),
    VoidVideoBinarySensorDescription(
        key="display_hdr_enabled",
        name="Display HDR output active",
        icon="mdi:monitor-shimmer",
        topics=(TOPIC_DISPLAY,),
        value_fn=lambda c: bool(c.get_field(TOPIC_DISPLAY, "hdr_enabled", False)),
    ),
    VoidVideoBinarySensorDescription(
        key="display_hdr_supported",
        name="Display HDR supported",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DISPLAY,),
        value_fn=lambda c: c.get_field(TOPIC_DISPLAY, "hdr_supported"),
    ),
    VoidVideoBinarySensorDescription(
        key="frame_packing_supported",
        name="3D frame packing supported",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DISPLAY_STEREO,),
        value_fn=lambda c: c.get_field(TOPIC_DISPLAY_STEREO, "frame_packing_supported"),
    ),
    VoidVideoBinarySensorDescription(
        key="frame_mixing_active",
        name="Frame mixing active",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_DIAG_STATS,),
        value_fn=lambda c: bool(c.get_field(TOPIC_DIAG_STATS, "mixing_active", False)),
    ),
    VoidVideoBinarySensorDescription(
        key="update_available",
        name="Update available",
        device_class=BinarySensorDeviceClass.UPDATE,
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_UPDATE,),
        value_fn=_update_available,
    ),
    VoidVideoBinarySensorDescription(
        key="license_valid",
        name="License valid",
        entity_category=EntityCategory.DIAGNOSTIC,
        topics=(TOPIC_LICENSE,),
        value_fn=lambda c: c.get_field(TOPIC_LICENSE, "valid"),
    ),
)


class VoidVideoBinarySensor(VoidVideoEntity, BinarySensorEntity):
    """A real-time binary sensor backed by VoidVideo bus topics."""

    entity_description: VoidVideoBinarySensorDescription

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        description: VoidVideoBinarySensorDescription,
    ) -> None:
        super().__init__(coordinator, description.key, description.topics)
        self.entity_description = description

    @property
    def is_on(self) -> bool | None:
        val: Any = self.entity_description.value_fn(self.coordinator)
        return None if val is None else bool(val)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo binary sensors."""
    coordinator = entry.runtime_data
    async_add_entities(VoidVideoBinarySensor(coordinator, desc) for desc in BINARY_SENSORS)
