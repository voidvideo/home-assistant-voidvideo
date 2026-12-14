"""Switch entities for boolean VoidVideo configuration controls."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from homeassistant.components.switch import SwitchEntity, SwitchEntityDescription
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import (
    TOPIC_CONFIG_CAPTURE,
    TOPIC_CONFIG_DISPLAY,
    TOPIC_CONFIG_HDR,
    TOPIC_CONFIG_LUT,
    TOPIC_CONFIG_VIDEO,
    TOPIC_CONFIG_ZOOM,
)
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity


@dataclass(frozen=True, kw_only=True)
class VoidVideoSwitchDescription(SwitchEntityDescription):
    """Describe a boolean configuration switch."""

    topic: str
    field: str


SWITCHES: tuple[VoidVideoSwitchDescription, ...] = (
    VoidVideoSwitchDescription(
        key="display_lut_enabled",
        name="Display LUT",
        icon="mdi:palette-advanced",
        topic=TOPIC_CONFIG_LUT,
        field="enabled",
    ),
    VoidVideoSwitchDescription(
        key="display_hdr_output",
        name="Display HDR output",
        icon="mdi:hdr",
        topic=TOPIC_CONFIG_DISPLAY,
        field="hdr_output_enabled",
    ),
    VoidVideoSwitchDescription(
        key="capture_low_latency",
        name="Capture low latency",
        icon="mdi:flash-outline",
        topic=TOPIC_CONFIG_CAPTURE,
        field="capture_low_latency",
    ),
    VoidVideoSwitchDescription(
        key="lldv_enabled",
        name="LLDV processing",
        icon="mdi:dolby",
        topic=TOPIC_CONFIG_CAPTURE,
        field="lldv_enabled",
    ),
    VoidVideoSwitchDescription(
        key="deband_enabled",
        name="Debanding",
        icon="mdi:gradient-horizontal",
        topic=TOPIC_CONFIG_VIDEO,
        field="deband_enabled",
    ),
    VoidVideoSwitchDescription(
        key="dither_enabled",
        name="Dithering",
        icon="mdi:blur",
        topic=TOPIC_CONFIG_VIDEO,
        field="dither_enabled",
    ),
    VoidVideoSwitchDescription(
        key="hdr_peak_detection",
        name="HDR peak detection",
        icon="mdi:brightness-auto",
        topic=TOPIC_CONFIG_HDR,
        field="peak_detection",
    ),
    VoidVideoSwitchDescription(
        key="zoom_nls_enabled",
        name="Non-linear stretch",
        icon="mdi:arrow-expand-horizontal",
        topic=TOPIC_CONFIG_ZOOM,
        field="nls_enabled",
    ),
)


class VoidVideoSwitch(VoidVideoEntity, SwitchEntity):
    """Switch bound to a boolean VoidVideo setting."""

    entity_description: VoidVideoSwitchDescription

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        description: VoidVideoSwitchDescription,
    ) -> None:
        super().__init__(coordinator, description.key, (description.topic,))
        self.entity_description = description

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.get_topic(self.entity_description.topic) is not None
        )

    @property
    def is_on(self) -> bool | None:
        val = self.coordinator.get_field(
            self.entity_description.topic, self.entity_description.field
        )
        return None if val is None else bool(val)

    async def async_turn_on(self, **kwargs: Any) -> None:
        section = self.entity_description.topic.removeprefix("config/")
        await self.coordinator.async_patch_setting(section, {self.entity_description.field: True})

    async def async_turn_off(self, **kwargs: Any) -> None:
        section = self.entity_description.topic.removeprefix("config/")
        await self.coordinator.async_patch_setting(section, {self.entity_description.field: False})


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo switch entities."""
    coordinator = entry.runtime_data
    async_add_entities(VoidVideoSwitch(coordinator, desc) for desc in SWITCHES)
