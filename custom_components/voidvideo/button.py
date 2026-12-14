"""Button entities for VoidVideo commands and host actions."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Mapping
from dataclasses import dataclass

from homeassistant.components.button import ButtonDeviceClass, ButtonEntity, ButtonEntityDescription
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .const import TOPIC_SYSTEM_POWER
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity


@dataclass(frozen=True, kw_only=True)
class VoidVideoButtonDescription(ButtonEntityDescription):
    """Describe an action button on the VoidVideo device."""

    press_fn: Callable[[VoidVideoCoordinator], Awaitable[object]]
    topics: tuple[str, ...] | None = None
    available_fn: Callable[[VoidVideoCoordinator], bool] | None = None


def _power_allowed(c: VoidVideoCoordinator, action: str) -> bool:
    power = c.get_topic(TOPIC_SYSTEM_POWER)
    if not isinstance(power, Mapping):
        return False
    entry = power.get(action)
    return (
        isinstance(entry, Mapping)
        and entry.get("permission") == "allowed"
        and power.get("active") is None
    )


BUTTONS: tuple[VoidVideoButtonDescription, ...] = (
    VoidVideoButtonDescription(
        key="toggle_menu",
        name="Toggle OSD menu",
        icon="mdi:menu",
        press_fn=lambda c: c.async_post_command("menu", "toggle"),
    ),
    VoidVideoButtonDescription(
        key="toggle_stats_overlay",
        name="Toggle stats overlay",
        icon="mdi:chart-box-outline",
        press_fn=lambda c: c.async_post_command("stats", "toggle"),
    ),
    VoidVideoButtonDescription(
        key="reset_stats",
        name="Reset statistics",
        icon="mdi:counter",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda c: c.async_post_command("stats", "reset"),
    ),
    VoidVideoButtonDescription(
        key="toggle_fullscreen",
        name="Toggle fullscreen",
        icon="mdi:fullscreen",
        press_fn=lambda c: c.async_post_command("app", "fullscreen"),
    ),
    VoidVideoButtonDescription(
        key="run_black_bar_benchmark",
        name="Run black-bar benchmark",
        icon="mdi:speedometer",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda c: c.async_core_command("cmd/blackbar/benchmark"),
    ),
    VoidVideoButtonDescription(
        key="reevaluate_display_mode",
        name="Re-evaluate display mode",
        icon="mdi:monitor-eye",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda c: c.async_post_endpoint("/api/v1/display/mode/actions/reevaluate"),
    ),
    VoidVideoButtonDescription(
        key="reset_display_gamma",
        name="Reset display gamma to linear",
        icon="mdi:chart-line",
        entity_category=EntityCategory.CONFIG,
        press_fn=lambda c: c.async_post_endpoint("/api/v1/display/gamma/actions/reset"),
    ),
    VoidVideoButtonDescription(
        key="reload_plugins",
        name="Reload plugins",
        icon="mdi:puzzle-outline",
        entity_category=EntityCategory.DIAGNOSTIC,
        press_fn=lambda c: c.async_post_endpoint("/api/v1/plugins/actions/reload"),
    ),
    VoidVideoButtonDescription(
        key="restart_host",
        name="Restart host",
        device_class=ButtonDeviceClass.RESTART,
        entity_category=EntityCategory.CONFIG,
        topics=(TOPIC_SYSTEM_POWER,),
        available_fn=lambda c: _power_allowed(c, "restart"),
        press_fn=lambda c: c.async_power_action("restart"),
    ),
    VoidVideoButtonDescription(
        key="shutdown_host",
        name="Shut down host",
        icon="mdi:power",
        entity_category=EntityCategory.CONFIG,
        topics=(TOPIC_SYSTEM_POWER,),
        available_fn=lambda c: _power_allowed(c, "shutdown"),
        press_fn=lambda c: c.async_power_action("shutdown"),
    ),
)


class VoidVideoButton(VoidVideoEntity, ButtonEntity):
    """Button entity invoking a VoidVideo command or owner action."""

    entity_description: VoidVideoButtonDescription

    def __init__(
        self,
        coordinator: VoidVideoCoordinator,
        description: VoidVideoButtonDescription,
    ) -> None:
        super().__init__(coordinator, description.key, description.topics)
        self.entity_description = description

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        if self.entity_description.available_fn is not None:
            return self.entity_description.available_fn(self.coordinator)
        return True

    async def async_press(self) -> None:
        await self.entity_description.press_fn(self.coordinator)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo button entities."""
    coordinator = entry.runtime_data
    async_add_entities(VoidVideoButton(coordinator, desc) for desc in BUTTONS)
