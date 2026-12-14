"""The VoidVideo Home Assistant integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from voidvideo_client import ProtocolError, TransportError

from .const import DOMAIN, PLATFORMS
from .coordinator import VoidVideoCoordinator
from .services import async_register_services, async_unregister_services

type VoidVideoConfigEntry = ConfigEntry[VoidVideoCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: VoidVideoConfigEntry) -> bool:
    """Set up VoidVideo from a config entry."""
    coordinator = VoidVideoCoordinator(hass, entry)
    try:
        await coordinator.async_start()
    except (TransportError, ProtocolError, OSError) as err:
        await coordinator.async_stop()
        raise ConfigEntryNotReady(
            f"Cannot connect to VoidVideo at {coordinator.base_url}: {err}"
        ) from err

    entry.runtime_data = coordinator
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator

    await async_register_services(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: VoidVideoConfigEntry) -> bool:
    """Unload a VoidVideo config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    coordinator = entry.runtime_data
    await coordinator.async_stop()
    domain_data = hass.data.get(DOMAIN, {})
    domain_data.pop(entry.entry_id, None)
    if not domain_data:
        async_unregister_services(hass)
    return unload_ok
