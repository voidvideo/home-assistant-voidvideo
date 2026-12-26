"""Domain services for advanced real-time VoidVideo automations."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN, MAX_SLOT_NAME_LENGTH
from .coordinator import VoidVideoCoordinator

SERVICE_PATCH_SETTING = "patch_setting"
SERVICE_SELECT_SETTING_SLOT = "select_setting_slot"
SERVICE_SAVE_SETTING_SLOT = "save_setting_slot"
SERVICE_RENAME_SETTING_SLOT = "rename_setting_slot"
SERVICE_CLEAR_SETTING_SLOT = "clear_setting_slot"
SERVICE_SELECT_SCREEN_PRESET = "select_screen_preset"
SERVICE_SET_DISPLAY_MODE = "set_display_mode"
SERVICE_SEND_COMMAND = "send_command"
SERVICE_INVOKE_ACTION = "invoke_action"

ALL_SERVICES = (
    SERVICE_PATCH_SETTING,
    SERVICE_SELECT_SETTING_SLOT,
    SERVICE_SAVE_SETTING_SLOT,
    SERVICE_RENAME_SETTING_SLOT,
    SERVICE_CLEAR_SETTING_SLOT,
    SERVICE_SELECT_SCREEN_PRESET,
    SERVICE_SET_DISPLAY_MODE,
    SERVICE_SEND_COMMAND,
    SERVICE_INVOKE_ACTION,
)

SLOT_SCHEMA = vol.All(vol.Coerce(int), vol.Range(min=0, max=9))


def _resolve_coordinators(hass: HomeAssistant, entry_id: str | None) -> list[VoidVideoCoordinator]:
    coordinators: dict[str, VoidVideoCoordinator] = hass.data.get(DOMAIN, {})
    if not coordinators:
        raise HomeAssistantError("No VoidVideo processor is configured")
    if entry_id:
        coord = coordinators.get(entry_id)
        if coord is None:
            raise HomeAssistantError(f"Unknown VoidVideo entry_id: {entry_id}")
        return [coord]
    return list(coordinators.values())


async def async_register_services(hass: HomeAssistant) -> None:
    """Register VoidVideo domain services once."""
    if hass.services.has_service(DOMAIN, SERVICE_PATCH_SETTING):
        return

    async def handle_patch_setting(call: ServiceCall) -> None:
        section: str = call.data["section"]
        patch: dict[str, Any] = dict(call.data["data"])
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_patch_setting(section, patch)

    async def handle_slot(operation: str, call: ServiceCall) -> None:
        slot = int(call.data["slot"])
        name = str(call.data.get("name", ""))
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_setting_slot(operation, slot, name)

    async def handle_select_preset(call: ServiceCall) -> None:
        preset_id: str = call.data["preset_id"]
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_select_screen_preset(preset_id)

    async def handle_set_display_mode(call: ServiceCall) -> None:
        body = {
            "width": int(call.data["width"]),
            "height": int(call.data["height"]),
            "refresh_rate": float(call.data["refresh_rate"]),
        }
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_post_endpoint("/api/v1/display/mode/actions/set", body)

    async def handle_send_command(call: ServiceCall) -> None:
        category: str = call.data["category"]
        action: str = call.data["action"]
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_post_command(category, action)

    async def handle_invoke_action(call: ServiceCall) -> None:
        action: dict[str, Any] = dict(call.data["action"])
        for coord in _resolve_coordinators(hass, call.data.get("entry_id")):
            await coord.async_invoke_action(action)

    hass.services.async_register(
        DOMAIN,
        SERVICE_PATCH_SETTING,
        handle_patch_setting,
        schema=vol.Schema(
            {
                vol.Required("section"): cv.string,
                vol.Required("data"): dict,
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )

    async def handle_select_slot(call: ServiceCall) -> None:
        await handle_slot("select", call)

    async def handle_save_slot(call: ServiceCall) -> None:
        await handle_slot("save", call)

    async def handle_rename_slot(call: ServiceCall) -> None:
        await handle_slot("rename", call)

    async def handle_clear_slot(call: ServiceCall) -> None:
        await handle_slot("clear", call)

    hass.services.async_register(
        DOMAIN,
        SERVICE_SELECT_SETTING_SLOT,
        handle_select_slot,
        schema=vol.Schema({vol.Required("slot"): SLOT_SCHEMA, vol.Optional("entry_id"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SAVE_SETTING_SLOT,
        handle_save_slot,
        schema=vol.Schema({vol.Required("slot"): SLOT_SCHEMA, vol.Optional("entry_id"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RENAME_SETTING_SLOT,
        handle_rename_slot,
        schema=vol.Schema(
            {
                vol.Required("slot"): SLOT_SCHEMA,
                vol.Required("name"): vol.All(cv.string, vol.Length(max=MAX_SLOT_NAME_LENGTH)),
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLEAR_SETTING_SLOT,
        handle_clear_slot,
        schema=vol.Schema({vol.Required("slot"): SLOT_SCHEMA, vol.Optional("entry_id"): cv.string}),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SELECT_SCREEN_PRESET,
        handle_select_preset,
        schema=vol.Schema(
            {vol.Required("preset_id"): cv.string, vol.Optional("entry_id"): cv.string}
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DISPLAY_MODE,
        handle_set_display_mode,
        schema=vol.Schema(
            {
                vol.Required("width"): vol.All(vol.Coerce(int), vol.Range(min=640, max=16384)),
                vol.Required("height"): vol.All(vol.Coerce(int), vol.Range(min=480, max=16384)),
                vol.Required("refresh_rate"): vol.All(
                    vol.Coerce(float), vol.Range(min=10.0, max=480.0)
                ),
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_COMMAND,
        handle_send_command,
        schema=vol.Schema(
            {
                vol.Required("category"): cv.string,
                vol.Required("action"): cv.string,
                vol.Optional("entry_id"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_INVOKE_ACTION,
        handle_invoke_action,
        schema=vol.Schema({vol.Required("action"): dict, vol.Optional("entry_id"): cv.string}),
    )


def async_unregister_services(hass: HomeAssistant) -> None:
    """Remove VoidVideo services when the last config entry unloads."""
    for name in ALL_SERVICES:
        if hass.services.has_service(DOMAIN, name):
            hass.services.async_remove(DOMAIN, name)
