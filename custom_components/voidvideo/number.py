"""Number entities for numeric VoidVideo configuration controls."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.components.number import NumberEntity, NumberEntityDescription, NumberMode
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import (
    TOPIC_CONFIG_DISPLAY,
    TOPIC_CONFIG_HDR,
    TOPIC_CONFIG_ZOOM,
    TOPIC_PLUGINS_CATALOG,
)
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity


@dataclass(frozen=True, kw_only=True)
class VoidVideoNumberDescription(NumberEntityDescription):
    """Describe a numeric VoidVideo configuration slider/box."""

    topic: str
    field: str
    default_min: float
    default_max: float
    default_step: float


NUMBERS: tuple[VoidVideoNumberDescription, ...] = (
    VoidVideoNumberDescription(
        key="display_white_level",
        name="Display white level",
        icon="mdi:brightness-7",
        native_unit_of_measurement="nits",
        mode=NumberMode.BOX,
        topic=TOPIC_CONFIG_DISPLAY,
        field="white_level",
        default_min=10.0,
        default_max=10000.0,
        default_step=1.0,
    ),
    VoidVideoNumberDescription(
        key="display_black_level",
        name="Display black level",
        icon="mdi:brightness-2",
        native_unit_of_measurement="nits",
        mode=NumberMode.BOX,
        topic=TOPIC_CONFIG_DISPLAY,
        field="black_level",
        default_min=0.0,
        default_max=10.0,
        default_step=0.001,
    ),
    VoidVideoNumberDescription(
        key="hdr_tone_exposure",
        name="HDR tone exposure",
        icon="mdi:exposure",
        mode=NumberMode.SLIDER,
        topic=TOPIC_CONFIG_HDR,
        field="tone_exposure",
        default_min=0.25,
        default_max=4.0,
        default_step=0.05,
    ),
    VoidVideoNumberDescription(
        key="hdr_contrast_recovery",
        name="HDR contrast recovery",
        icon="mdi:contrast-circle",
        mode=NumberMode.SLIDER,
        topic=TOPIC_CONFIG_HDR,
        field="contrast_recovery",
        default_min=0.0,
        default_max=2.0,
        default_step=0.05,
    ),
    VoidVideoNumberDescription(
        key="zoom_nls_x",
        name="Non-linear stretch horizontal",
        icon="mdi:arrow-expand-horizontal",
        mode=NumberMode.SLIDER,
        topic=TOPIC_CONFIG_ZOOM,
        field="nls_x",
        default_min=0.0,
        default_max=1.0,
        default_step=0.05,
    ),
)


class VoidVideoNumber(VoidVideoEntity, NumberEntity):
    """Number entity bound to a numeric VoidVideo configuration field."""

    entity_description: VoidVideoNumberDescription

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        description: VoidVideoNumberDescription,
    ) -> None:
        super().__init__(coordinator, description.key, (description.topic, TOPIC_PLUGINS_CATALOG))
        self.entity_description = description

    @property
    def available(self) -> bool:
        return (
            super().available
            and self.coordinator.get_topic(self.entity_description.topic) is not None
        )

    @property
    def native_min_value(self) -> float:
        lo, _, _ = self.coordinator.field_range(
            self.entity_description.topic, self.entity_description.field
        )
        return float(lo) if lo is not None else self.entity_description.default_min

    @property
    def native_max_value(self) -> float:
        _, hi, _ = self.coordinator.field_range(
            self.entity_description.topic, self.entity_description.field
        )
        return float(hi) if hi is not None else self.entity_description.default_max

    @property
    def native_step(self) -> float:
        _, _, step = self.coordinator.field_range(
            self.entity_description.topic, self.entity_description.field
        )
        return (
            float(step) if step is not None and step > 0 else self.entity_description.default_step
        )

    @property
    def native_value(self) -> float | None:
        val = self.coordinator.get_field(
            self.entity_description.topic, self.entity_description.field
        )
        if not isinstance(val, (int, float)):
            return None
        step = self.native_step
        decimals = (
            max(0, len(f"{step:.6f}".rstrip("0").split(".")[1])) if "." in f"{step:.6f}" else 0
        )
        return round(float(val), decimals)

    async def async_set_native_value(self, value: float) -> None:
        section = self.entity_description.topic.removeprefix("config/")
        await self.coordinator.async_patch_setting(
            section, {self.entity_description.field: float(value)}
        )


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo number entities."""
    coordinator = entry.runtime_data
    async_add_entities(VoidVideoNumber(coordinator, desc) for desc in NUMBERS)
