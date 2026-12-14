"""Config flow and options flow for the VoidVideo integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from voidvideo_client import AsyncVoidVideoClient, ProtocolError, TransportError

from .const import (
    CONF_EMIT_SCENE_EVENTS,
    CONF_TELEMETRY_INTERVAL,
    CONF_USE_TLS,
    DEFAULT_EMIT_SCENE_EVENTS,
    DEFAULT_NAME,
    DEFAULT_PORT,
    DEFAULT_TELEMETRY_INTERVAL,
    DOMAIN,
    MAX_TELEMETRY_INTERVAL,
    MIN_TELEMETRY_INTERVAL,
)
from .coordinator import build_base_url

_LOGGER = logging.getLogger(__name__)


async def _validate_connection(
    hass: HomeAssistant, host: str, port: int, use_tls: bool
) -> dict[str, str]:
    """Verify the processor webserver is reachable and return stable device metadata."""
    base_url = build_base_url(host, port, use_tls)
    session = async_get_clientsession(hass)
    client = await hass.async_add_executor_job(
        lambda: AsyncVoidVideoClient(base_url, session=session, timeout=10.0)
    )
    try:
        health = await client.get_json("/api/v1/health")
        if not isinstance(health, Mapping) or health.get("status") != "ok":
            raise ProtocolError("unexpected /api/v1/health payload")
        unique_id = f"{host.strip().lower()}:{port}"
        try:
            await client.sync_contracts()
            async with client.events() as stream:
                hydrated = await stream.hydrate()
                device_hash = hydrated.get("state/device/hash")
                if isinstance(device_hash, Mapping) and isinstance(
                    device_hash.get("device_hash"), str
                ):
                    candidate = device_hash["device_hash"].strip()
                    if candidate:
                        unique_id = candidate
        except (TransportError, ProtocolError) as err:
            _LOGGER.debug("Using host:port fallback unique_id for %s: %s", base_url, err)
        return {"unique_id": unique_id, "base_url": base_url}
    finally:
        await client.aclose()


class VoidVideoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow for VoidVideo."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            use_tls = bool(user_input[CONF_USE_TLS])
            name = user_input.get(CONF_NAME, DEFAULT_NAME).strip() or DEFAULT_NAME
            try:
                info = await _validate_connection(self.hass, host, port, use_tls)
            except ValueError:
                errors["base"] = "invalid_host"
            except (TransportError, OSError):
                errors["base"] = "cannot_connect"
            except ProtocolError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error connecting to VoidVideo at %s:%s", host, port)
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["unique_id"])
                self._abort_if_unique_id_configured()
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_USE_TLS: use_tls,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=(user_input or {}).get(CONF_HOST, "")): str,
                vol.Required(
                    CONF_PORT, default=(user_input or {}).get(CONF_PORT, DEFAULT_PORT)
                ): vol.All(vol.Coerce(int), vol.Range(min=1, max=65535)),
                vol.Optional(
                    CONF_USE_TLS, default=(user_input or {}).get(CONF_USE_TLS, False)
                ): bool,
                vol.Optional(
                    CONF_NAME, default=(user_input or {}).get(CONF_NAME, DEFAULT_NAME)
                ): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            use_tls = bool(user_input[CONF_USE_TLS])
            try:
                await _validate_connection(self.hass, host, port, use_tls)
            except ValueError:
                errors["base"] = "invalid_host"
            except (TransportError, OSError):
                errors["base"] = "cannot_connect"
            except ProtocolError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error reconfiguring VoidVideo")
                errors["base"] = "unknown"
            else:
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_USE_TLS: use_tls,
                    },
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data.get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_USE_TLS, default=entry.data.get(CONF_USE_TLS, False)): bool,
            }
        )
        return self.async_show_form(step_id="reconfigure", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> VoidVideoOptionsFlow:
        return VoidVideoOptionsFlow()


class VoidVideoOptionsFlow(OptionsFlow):
    """Configure telemetry throttling and optional scene-change events."""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_TELEMETRY_INTERVAL,
                    default=self.config_entry.options.get(
                        CONF_TELEMETRY_INTERVAL, DEFAULT_TELEMETRY_INTERVAL
                    ),
                ): vol.All(
                    vol.Coerce(float),
                    vol.Range(min=MIN_TELEMETRY_INTERVAL, max=MAX_TELEMETRY_INTERVAL),
                ),
                vol.Optional(
                    CONF_EMIT_SCENE_EVENTS,
                    default=self.config_entry.options.get(
                        CONF_EMIT_SCENE_EVENTS, DEFAULT_EMIT_SCENE_EVENTS
                    ),
                ): bool,
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)
