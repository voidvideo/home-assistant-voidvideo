"""Config flow and options flow for the VoidVideo integration."""

from __future__ import annotations

import logging
from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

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
    CONF_API_TOKEN,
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
    WS_SUBSCRIPTION_TOPICS,
)
from .coordinator import build_base_url

if TYPE_CHECKING:
    from homeassistant.helpers.service_info.zeroconf import ZeroconfServiceInfo

_LOGGER = logging.getLogger(__name__)


class _AuthError(Exception):
    """Raised when the processor requires a valid Bearer token (HTTP 401)."""


async def _validate_connection(
    hass: HomeAssistant,
    host: str,
    port: int,
    use_tls: bool,
    api_token: str | None = None,
) -> dict[str, Any]:
    """Verify the processor webserver is reachable and return stable device metadata."""
    base_url = build_base_url(host, port, use_tls)
    session = async_get_clientsession(hass)
    token = api_token.strip() if api_token and api_token.strip() else None
    client = await hass.async_add_executor_job(
        lambda: AsyncVoidVideoClient(
            base_url,
            api_token=token,
            session=session,
            timeout=10.0,
        )
    )
    try:
        health = await client.get_json("/api/v1/health")
        if not isinstance(health, Mapping) or health.get("status") != "ok":
            raise ProtocolError("unexpected /api/v1/health payload")
        if health.get("auth_required") and not token:
            raise _AuthError("bearer token required")
        try:
            await client.sync_contracts()
            async with client.events(topics=WS_SUBSCRIPTION_TOPICS) as stream:
                hydrated = await stream.hydrate()
        except TransportError as err:
            if "HTTP 401" in str(err) or "401" in str(err):
                raise _AuthError(str(err)) from err
            raise
        unique_id = f"{host.strip().lower()}:{port}"
        if isinstance(health.get("device_hash"), str) and health["device_hash"].strip():
            unique_id = health["device_hash"].strip()
        else:
            device_hash = hydrated.get("state/device/hash")
            if isinstance(device_hash, Mapping) and isinstance(device_hash.get("device_hash"), str):
                candidate = device_hash["device_hash"].strip()
                if candidate:
                    unique_id = candidate
        return {
            "unique_id": unique_id,
            "base_url": base_url,
            "auth_required": bool(health.get("auth_required", False)),
        }
    finally:
        await client.aclose()


class VoidVideoConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle config flow and Zeroconf discovery for VoidVideo."""

    VERSION = 1

    def __init__(self) -> None:
        self._discovered_host: str = ""
        self._discovered_port: int = DEFAULT_PORT
        self._discovered_name: str = DEFAULT_NAME
        self._discovered_auth_required: bool = False

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            use_tls = bool(user_input[CONF_USE_TLS])
            api_token = str(user_input.get(CONF_API_TOKEN) or "").strip()
            name = user_input.get(CONF_NAME, DEFAULT_NAME).strip() or DEFAULT_NAME
            try:
                info = await _validate_connection(self.hass, host, port, use_tls, api_token)
            except _AuthError:
                errors["base"] = "invalid_auth"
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
                data: dict[str, Any] = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_USE_TLS: use_tls,
                }
                if api_token:
                    data[CONF_API_TOKEN] = api_token
                return self.async_create_entry(title=name, data=data)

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
                    CONF_API_TOKEN, default=(user_input or {}).get(CONF_API_TOKEN, "")
                ): str,
                vol.Optional(
                    CONF_NAME, default=(user_input or {}).get(CONF_NAME, DEFAULT_NAME)
                ): str,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    async def async_step_zeroconf(self, discovery_info: ZeroconfServiceInfo) -> ConfigFlowResult:
        """Handle automatic mDNS/Zeroconf discovery (`_voidvideo._tcp.local.`)."""
        host = discovery_info.host
        port = discovery_info.port or DEFAULT_PORT
        props = discovery_info.properties or {}
        device_hash = str(props.get("device_hash") or "").strip()
        unique_id = device_hash or f"{host.strip().lower()}:{port}"
        await self.async_set_unique_id(unique_id)
        self._abort_if_unique_id_configured(updates={CONF_HOST: host, CONF_PORT: port})

        raw_name = (discovery_info.name or "").removesuffix("._voidvideo._tcp.local.").strip()
        self._discovered_host = host
        self._discovered_port = port
        self._discovered_name = raw_name or DEFAULT_NAME
        self._discovered_auth_required = str(props.get("auth_required", "")).lower() == "true"
        self.context["title_placeholders"] = {"name": self._discovered_name, "host": host}
        return await self.async_step_zeroconf_confirm()

    async def async_step_zeroconf_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Confirm adding a discovered VoidVideo processor."""
        errors: dict[str, str] = {}
        if user_input is not None:
            name = str(user_input.get(CONF_NAME) or self._discovered_name).strip() or DEFAULT_NAME
            api_token = str(user_input.get(CONF_API_TOKEN) or "").strip()
            try:
                info = await _validate_connection(
                    self.hass,
                    self._discovered_host,
                    self._discovered_port,
                    False,
                    api_token,
                )
            except _AuthError:
                errors["base"] = "invalid_auth"
            except (TransportError, OSError):
                errors["base"] = "cannot_connect"
            except ProtocolError:
                errors["base"] = "invalid_response"
            except Exception:
                _LOGGER.exception("Unexpected error confirming discovered VoidVideo processor")
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(info["unique_id"])
                self._abort_if_unique_id_configured()
                data: dict[str, Any] = {
                    CONF_HOST: self._discovered_host,
                    CONF_PORT: self._discovered_port,
                    CONF_USE_TLS: False,
                }
                if api_token:
                    data[CONF_API_TOKEN] = api_token
                return self.async_create_entry(title=name, data=data)

        token_field: Any = (
            vol.Required(CONF_API_TOKEN, default=(user_input or {}).get(CONF_API_TOKEN, ""))
            if self._discovered_auth_required
            else vol.Optional(CONF_API_TOKEN, default=(user_input or {}).get(CONF_API_TOKEN, ""))
        )
        schema = vol.Schema(
            {
                vol.Optional(
                    CONF_NAME,
                    default=(user_input or {}).get(CONF_NAME, self._discovered_name),
                ): str,
                token_field: str,
            }
        )
        return self.async_show_form(
            step_id="zeroconf_confirm",
            data_schema=schema,
            description_placeholders={
                "host": self._discovered_host,
                "port": str(self._discovered_port),
            },
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            use_tls = bool(user_input[CONF_USE_TLS])
            api_token = str(user_input.get(CONF_API_TOKEN) or "").strip()
            try:
                await _validate_connection(self.hass, host, port, use_tls, api_token)
            except _AuthError:
                errors["base"] = "invalid_auth"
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
                updates: dict[str, Any] = {
                    CONF_HOST: host,
                    CONF_PORT: port,
                    CONF_USE_TLS: use_tls,
                    CONF_API_TOKEN: api_token,
                }
                return self.async_update_reload_and_abort(entry, data_updates=updates)

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST, default=entry.data.get(CONF_HOST, "")): str,
                vol.Required(CONF_PORT, default=entry.data.get(CONF_PORT, DEFAULT_PORT)): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=65535)
                ),
                vol.Optional(CONF_USE_TLS, default=entry.data.get(CONF_USE_TLS, False)): bool,
                vol.Optional(CONF_API_TOKEN, default=entry.data.get(CONF_API_TOKEN, "")): str,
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
