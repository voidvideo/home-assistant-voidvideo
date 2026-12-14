"""Shared base entity for VoidVideo."""

from __future__ import annotations

from collections.abc import Mapping

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import DOMAIN, MANUFACTURER, TOPIC_GPU, TOPIC_SYSTEM
from .coordinator import VoidVideoCoordinator


class VoidVideoEntity(Entity):
    """Base entity bound to one or more VoidVideo bus topics."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        key: str,
        topics: tuple[str, ...] | None = None,
    ) -> None:
        self.coordinator = coordinator
        self._topics = topics
        self._attr_unique_id = f"{coordinator.device_id}_{key}"

    @property
    def available(self) -> bool:
        return self.coordinator.connected

    @property
    def device_info(self) -> DeviceInfo:
        system = self.coordinator.get_topic(TOPIC_SYSTEM)
        gpu = self.coordinator.get_topic(TOPIC_GPU)
        model = "VoidVideo Processor"
        if (
            isinstance(gpu, Mapping)
            and isinstance(gpu.get("device_name"), str)
            and gpu["device_name"]
        ):
            model = f"VoidVideo ({gpu['device_name']})"
        hw_version = None
        if isinstance(system, Mapping):
            os_info = system.get("os")
            if isinstance(os_info, Mapping):
                platform = os_info.get("platform")
                arch = os_info.get("architecture")
                if platform and arch:
                    hw_version = f"{platform}/{arch}"
        return DeviceInfo(
            identifiers={(DOMAIN, self.coordinator.device_id)},
            name=self.coordinator.entry.title,
            manufacturer=MANUFACTURER,
            model=model,
            sw_version=self.coordinator.device_version,
            hw_version=hw_version,
            configuration_url=self.coordinator.base_url,
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(
            self.coordinator.add_topic_listener(self._topics, self.async_write_ha_state)
        )
