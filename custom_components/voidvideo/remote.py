"""Remote entity for OSD navigation, overlay toggles, and Setting Slot hotkeys."""

from __future__ import annotations

import asyncio
from collections.abc import Iterable
from typing import Any

from homeassistant.components.remote import (
    ATTR_DELAY_SECS,
    ATTR_NUM_REPEATS,
    DEFAULT_DELAY_SECS,
    DEFAULT_NUM_REPEATS,
    RemoteEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from . import VoidVideoConfigEntry
from .coordinator import VoidVideoCoordinator
from .entity import VoidVideoEntity

# Maps HA remote command names to `/api/v1/actions/{category}/{action}` pairs.
REMOTE_ACTION_MAP: dict[str, tuple[str, str]] = {
    "menu_toggle": ("menu", "toggle"),
    "menu_show": ("menu", "show"),
    "menu_hide": ("menu", "hide"),
    "menu_up": ("menu", "up"),
    "menu_down": ("menu", "down"),
    "menu_left": ("menu", "left"),
    "menu_right": ("menu", "right"),
    "menu_enter": ("menu", "enter"),
    "menu_select": ("menu", "enter"),
    "menu_back": ("menu", "back"),
    "stats_toggle": ("stats", "toggle"),
    "stats_show": ("stats", "show"),
    "stats_hide": ("stats", "hide"),
    "stats_reset": ("stats", "reset"),
    "fullscreen_toggle": ("app", "fullscreen"),
    "plugins_reload": ("plugins", "reload"),
}


class VoidVideoRemote(VoidVideoEntity, RemoteEntity):
    """Remote control entity for VoidVideo OSD navigation and quick slot switching."""

    _attr_name = "Remote"
    _attr_icon = "mdi:remote"

    def __init__(self, coordinator: VoidVideoCoordinator) -> None:
        super().__init__(coordinator, "remote", None)

    @property
    def is_on(self) -> bool:
        return self.coordinator.connected

    async def async_send_command(self, command: Iterable[str], **kwargs: Any) -> None:
        num_repeats = int(kwargs.get(ATTR_NUM_REPEATS, DEFAULT_NUM_REPEATS))
        delay_secs = float(kwargs.get(ATTR_DELAY_SECS, DEFAULT_DELAY_SECS))
        commands = list(command)

        for repeat_index in range(max(1, num_repeats)):
            for cmd in commands:
                normalized = cmd.strip().lower()
                if normalized in REMOTE_ACTION_MAP:
                    category, action = REMOTE_ACTION_MAP[normalized]
                    await self.coordinator.async_post_command(category, action)
                elif normalized == "blackbar_benchmark":
                    await self.coordinator.async_core_command("cmd/blackbar/benchmark")
                elif normalized.startswith("slot_") and normalized[5:].isdigit():
                    slot = int(normalized[5:])
                    if 0 <= slot <= 9:
                        await self.coordinator.async_setting_slot("select", slot)
                    else:
                        raise HomeAssistantError(f"Setting slot out of range: {slot}")
                elif "/" in normalized:
                    category, action = normalized.split("/", 1)
                    await self.coordinator.async_post_command(category, action)
                else:
                    raise HomeAssistantError(
                        f"Unsupported VoidVideo remote command '{cmd}'. "
                        f"Supported: {', '.join(sorted(REMOTE_ACTION_MAP))}, "
                        "blackbar_benchmark, slot_0..slot_9"
                    )
                if delay_secs > 0 and (repeat_index < num_repeats - 1 or cmd != commands[-1]):
                    await asyncio.sleep(delay_secs)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: VoidVideoConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up VoidVideo remote entity."""
    async_add_entities([VoidVideoRemote(entry.runtime_data)])
