"""Real-time WebSocket coordinator and client manager for VoidVideo."""

from __future__ import annotations

import asyncio
import copy
import logging
import time
from collections.abc import Callable, Mapping
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from voidvideo_client import AsyncVoidVideoClient, ProtocolError, TransportError
from voidvideo_client.generated.http.errors import SDKError
from voidvideo_client.generated.models import DisplayMode

from .const import (
    CONF_API_TOKEN,
    CONF_EMIT_SCENE_EVENTS,
    CONF_TELEMETRY_INTERVAL,
    CONF_USE_TLS,
    DEFAULT_EMIT_SCENE_EVENTS,
    DEFAULT_PORT,
    DEFAULT_TELEMETRY_INTERVAL,
    EOTF_LABELS,
    EVENT_VOIDVIDEO,
    THROTTLED_TOPICS,
    TOPIC_CONFIG_COLOR,
    TOPIC_DEVICE_HASH,
    TOPIC_EVENT_CAPTURE,
    TOPIC_EVENT_DISPLAY_OP,
    TOPIC_PLUGINS_CATALOG,
    TOPIC_RELEASE_IDENTITY,
    TOPIC_SCREEN_PRESETS,
    TOPIC_SETTING_SLOTS,
    TOPIC_SIGNAL_ASPECT_RATIO,
    TOPIC_SIGNAL_CONTENT,
    TOPIC_SIGNAL_SCENE_CHANGE,
    TOPIC_SYSTEM,
    TOPIC_UI_TOAST,
    WS_SUBSCRIPTION_TOPICS,
)
from .protocol import (
    core_command_action,
    format_aspect_ratio_label,
    plugin_slot_action,
    power_action,
    setting_slot_action,
)

_LOGGER = logging.getLogger(__name__)

_BACKOFF_INITIAL = 1.0
_BACKOFF_MAX = 30.0

Listener = Callable[[], None]


def build_base_url(host: str, port: int = DEFAULT_PORT, use_tls: bool = False) -> str:
    """Build the processor HTTP origin URL."""
    scheme = "https" if use_tls else "http"
    cleaned = host.strip().removeprefix("http://").removeprefix("https://").rstrip("/")
    if ":" in cleaned and not cleaned.startswith("["):
        return f"{scheme}://{cleaned}"
    return f"{scheme}://{cleaned}:{port}"


def format_signal_mode(content: Mapping[str, Any] | None) -> str:
    """Format `state/signal/content` into a stable human-readable signal format."""
    if not content:
        return "No Signal"
    if content.get("lldv_active"):
        return "Dolby Vision (LLDV)"
    eotf = content.get("eotf_type")
    if isinstance(eotf, str):
        return EOTF_LABELS.get(eotf, f"Unknown ({eotf})")
    return "Unknown"


def is_hdr_content(content: Mapping[str, Any] | None) -> bool:
    """Return True when `state/signal/content` represents HDR or LLDV."""
    if not isinstance(content, Mapping):
        return False
    if content.get("lldv_active"):
        return True
    eotf = content.get("eotf_type")
    return isinstance(eotf, str) and eotf in {"hlg", "pq"}


class VoidVideoCoordinator:
    """Maintains a live push WebSocket connection and owner contract cache."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.base_url = build_base_url(
            entry.data[CONF_HOST],
            entry.data.get(CONF_PORT, DEFAULT_PORT),
            entry.data.get(CONF_USE_TLS, False),
        )
        raw_token = entry.data.get(CONF_API_TOKEN)
        self.api_token: str | None = (
            raw_token.strip() if isinstance(raw_token, str) and raw_token.strip() else None
        )
        self.client: AsyncVoidVideoClient | None = None
        self.connected = False
        self.data: dict[str, Any] = {}
        self.owner_contracts: dict[str, Any] = {}
        self._listeners: dict[str, set[Listener]] = {}
        self._global_listeners: set[Listener] = set()
        self._connection_listeners: set[Listener] = set()
        self._last_throttled_dispatch: dict[str, float] = {}
        self._ws_task: asyncio.Task[None] | None = None
        self._initial_ready = asyncio.Event()
        self._stopped = False

    @property
    def telemetry_interval(self) -> float:
        return float(self.entry.options.get(CONF_TELEMETRY_INTERVAL, DEFAULT_TELEMETRY_INTERVAL))

    @property
    def emit_scene_events(self) -> bool:
        return bool(self.entry.options.get(CONF_EMIT_SCENE_EVENTS, DEFAULT_EMIT_SCENE_EVENTS))

    @property
    def device_id(self) -> str:
        """Stable unique identifier for the connected VoidVideo processor."""
        hash_rec = self.get_topic(TOPIC_DEVICE_HASH)
        if isinstance(hash_rec, Mapping) and isinstance(hash_rec.get("device_hash"), str):
            val = hash_rec["device_hash"].strip()
            if val:
                return val
        if self.entry.unique_id:
            return self.entry.unique_id
        return self.entry.entry_id

    @property
    def device_version(self) -> str | None:
        system = self.get_topic(TOPIC_SYSTEM)
        if isinstance(system, Mapping) and isinstance(system.get("version"), str):
            return system["version"]
        release = self.get_topic(TOPIC_RELEASE_IDENTITY)
        if isinstance(release, Mapping) and isinstance(release.get("manifest_id"), str):
            return release["manifest_id"]
        return None

    async def async_start(self) -> None:
        """Initialize the async client, sync live contracts, and start the WS loop."""
        session = async_get_clientsession(self.hass)

        def _create_client() -> AsyncVoidVideoClient:
            client = AsyncVoidVideoClient(
                self.base_url,
                api_token=self.api_token,
                session=session,
            )
            # Warm the lazy generated resource in the executor so submodule imports
            # (including pydantic.type_adapter) never run on the event loop.
            _ = client.default
            return client

        # Construct in executor so loading bundled schema JSON never blocks the event loop.
        self.client = await self.hass.async_add_executor_job(_create_client)
        await self._sync_and_fetch_metadata()
        self._stopped = False
        self._ws_task = self.entry.async_create_background_task(
            self.hass,
            self._ws_loop(),
            name=f"voidvideo_ws_{self.entry.entry_id}",
        )
        # Wait briefly for initial hydration so entities start with live values.
        try:
            await asyncio.wait_for(self._initial_ready.wait(), timeout=10.0)
        except TimeoutError:
            _LOGGER.warning(
                "Timed out waiting for initial VoidVideo WebSocket hydration from %s; "
                "retrying in background",
                self.base_url,
            )

    async def async_stop(self) -> None:
        """Stop background streaming and close owned client resources."""
        self._stopped = True
        if self._ws_task is not None:
            self._ws_task.cancel()
            try:
                await self._ws_task
            except asyncio.CancelledError:
                pass
            self._ws_task = None
        if self.client is not None:
            await self.client.aclose()
            self.client = None
        self.connected = False

    async def _sync_and_fetch_metadata(self) -> None:
        """Sync live OpenAPI/AsyncAPI contracts and owner UI choices from the processor."""
        assert self.client is not None
        await self.client.sync_contracts()
        try:
            contracts = await self.client.get_json("/api/v1/contracts", use_etag=True)
            if isinstance(contracts, dict):
                self.owner_contracts = contracts
        except (TransportError, ProtocolError) as err:
            _LOGGER.debug("Could not fetch /api/v1/contracts from %s: %s", self.base_url, err)

    async def _ws_loop(self) -> None:
        """Maintain a persistent WebSocket stream with exponential reconnect backoff."""
        backoff = _BACKOFF_INITIAL
        while not self._stopped:
            assert self.client is not None
            try:
                async with self.client.events(topics=WS_SUBSCRIPTION_TOPICS) as stream:
                    hydrated = await stream.hydrate()
                    self.data = {k: copy.deepcopy(v) for k, v in hydrated.items()}
                    self.connected = True
                    backoff = _BACKOFF_INITIAL
                    self._initial_ready.set()
                    self._notify_all()
                    async for event in stream:
                        await self._handle_event(event)
            except asyncio.CancelledError:
                raise
            except ProtocolError as err:
                _LOGGER.warning(
                    "VoidVideo protocol/contract mismatch on %s (%s); refreshing contracts",
                    self.base_url,
                    err,
                )
                self._mark_disconnected()
                try:
                    await self._sync_and_fetch_metadata()
                except (TransportError, ProtocolError) as sync_err:
                    _LOGGER.debug("Contract refresh failed: %s", sync_err)
            except (TransportError, OSError) as err:
                _LOGGER.warning("VoidVideo WebSocket disconnected (%s): %s", self.base_url, err)
                self._mark_disconnected()
            except Exception:
                _LOGGER.exception(
                    "Unexpected error in VoidVideo WebSocket loop (%s)", self.base_url
                )
                self._mark_disconnected()

            if self._stopped:
                break
            await asyncio.sleep(backoff)
            backoff = min(backoff * 2.0, _BACKOFF_MAX)

    def _mark_disconnected(self) -> None:
        if self.connected:
            self.connected = False
            self._notify_all()

    async def _handle_event(self, event: Mapping[str, Any]) -> None:
        kind = event.get("type")
        if kind == "contracts.changed":
            self.hass.async_create_task(self._refresh_contracts_bg())
            return
        topic = event.get("topic")
        if not isinstance(topic, str):
            return

        previous = self.data.get(topic)
        if kind in {"state.snapshot", "state.updated"}:
            payload = copy.deepcopy(event.get("data"))
            self.data[topic] = payload
            self._emit_automation_events(topic, previous, payload)
            if topic in {TOPIC_PLUGINS_CATALOG, TOPIC_CONFIG_COLOR}:
                # Plugins or custom color spaces changed; refresh owner choice lists & contracts.
                self.hass.async_create_task(self._refresh_contracts_bg())
        elif kind in {"state.unavailable", "state.removed"}:
            self.data.pop(topic, None)
            self._emit_automation_events(topic, previous, None)
        else:
            return

        if topic in THROTTLED_TOPICS:
            now = time.monotonic()
            last = self._last_throttled_dispatch.get(topic, 0.0)
            if now - last < self.telemetry_interval:
                return
            self._last_throttled_dispatch[topic] = now
        self._notify_topic(topic)

    async def _refresh_contracts_bg(self) -> None:
        try:
            await self._sync_and_fetch_metadata()
            self._notify_all()
        except (TransportError, ProtocolError) as err:
            _LOGGER.debug("Background contract refresh skipped: %s", err)

    def _fire_event(self, event_kind: str, payload: dict[str, Any]) -> None:
        self.hass.bus.async_fire(
            EVENT_VOIDVIDEO,
            {
                "entry_id": self.entry.entry_id,
                "device_id": self.device_id,
                "kind": event_kind,
                **payload,
            },
        )

    def _emit_automation_events(self, topic: str, previous: Any, current: Any) -> None:
        if topic == TOPIC_UI_TOAST and isinstance(current, Mapping):
            self._fire_event(
                "toast",
                {
                    "category": current.get("category", "info"),
                    "message": current.get("message", ""),
                },
            )
            return
        if topic == TOPIC_EVENT_CAPTURE and isinstance(current, Mapping):
            self._fire_event("capture", {"data": dict(current)})
            return
        if topic == TOPIC_EVENT_DISPLAY_OP and isinstance(current, Mapping):
            self._fire_event("display_operation", {"data": dict(current)})
            return
        if topic == TOPIC_SIGNAL_SCENE_CHANGE and self.emit_scene_events:
            self._fire_event("scene_change", {"data": current})
            return
        if topic == TOPIC_SIGNAL_ASPECT_RATIO:
            old_valid = (
                bool(previous.get("snap_value_valid")) if isinstance(previous, Mapping) else False
            )
            old_snap = previous.get("snap_aspect_ratio") if old_valid else None
            old_locked = bool(previous.get("locked")) if old_valid else False
            if isinstance(current, Mapping):
                new_valid = bool(current.get("snap_value_valid"))
                new_snap = current.get("snap_aspect_ratio") if new_valid else None
                new_locked = bool(current.get("locked")) if new_valid else False
                if new_valid and (
                    not old_valid or old_snap != new_snap or old_locked != new_locked
                ):
                    self._fire_event(
                        "aspect_ratio_changed",
                        {
                            "aspect_ratio": new_snap,
                            "previous_aspect_ratio": old_snap,
                            "measured_aspect_ratio": current.get("measured_aspect_ratio"),
                            "label": format_aspect_ratio_label(
                                float(new_snap) if isinstance(new_snap, (int, float)) else None
                            ),
                            "valid": True,
                            "locked": new_locked,
                            "frame_width": current.get("frame_width"),
                            "frame_height": current.get("frame_height"),
                        },
                    )
                elif old_valid and not new_valid:
                    self._fire_event(
                        "aspect_ratio_changed",
                        {
                            "aspect_ratio": None,
                            "previous_aspect_ratio": old_snap,
                            "measured_aspect_ratio": None,
                            "label": None,
                            "valid": False,
                            "locked": False,
                            "frame_width": current.get("frame_width"),
                            "frame_height": current.get("frame_height"),
                        },
                    )
            elif old_valid:
                self._fire_event(
                    "aspect_ratio_changed",
                    {
                        "aspect_ratio": None,
                        "previous_aspect_ratio": old_snap,
                        "measured_aspect_ratio": None,
                        "label": None,
                        "valid": False,
                        "locked": False,
                        "frame_width": None,
                        "frame_height": None,
                    },
                )
            return
        if topic == TOPIC_SIGNAL_CONTENT:
            old_fmt = format_signal_mode(previous if isinstance(previous, Mapping) else None)
            new_fmt = format_signal_mode(current if isinstance(current, Mapping) else None)
            if old_fmt != new_fmt:
                self._fire_event(
                    "signal_format_changed",
                    {
                        "format": new_fmt,
                        "previous_format": old_fmt,
                        "hdr": is_hdr_content(current if isinstance(current, Mapping) else None),
                        "lldv": bool(isinstance(current, Mapping) and current.get("lldv_active")),
                        "width": current.get("frame_width")
                        if isinstance(current, Mapping)
                        else None,
                        "height": current.get("frame_height")
                        if isinstance(current, Mapping)
                        else None,
                        "frame_rate": current.get("frame_rate")
                        if isinstance(current, Mapping)
                        else None,
                    },
                )
            return
        if topic == TOPIC_SETTING_SLOTS and isinstance(current, Mapping):
            old_slot = previous.get("active_slot") if isinstance(previous, Mapping) else None
            new_slot = current.get("active_slot")
            if old_slot != new_slot and new_slot is not None:
                slot_name = ""
                for summary in current.get("slots", []):
                    if isinstance(summary, Mapping) and summary.get("slot") == new_slot:
                        slot_name = str(summary.get("name", ""))
                        break
                self._fire_event(
                    "setting_slot_changed",
                    {"slot": new_slot, "previous_slot": old_slot, "name": slot_name},
                )
            return
        if topic == TOPIC_SCREEN_PRESETS and isinstance(current, Mapping):
            old_id = previous.get("selected_id") if isinstance(previous, Mapping) else None
            new_id = current.get("selected_id")
            if old_id != new_id:
                preset_name = ""
                cur_preset = current.get("current")
                if isinstance(cur_preset, Mapping):
                    preset_name = str(cur_preset.get("name", ""))
                self._fire_event(
                    "screen_preset_changed",
                    {"preset_id": new_id, "previous_preset_id": old_id, "name": preset_name},
                )

    def add_topic_listener(
        self, topics: tuple[str, ...] | None, listener: Listener
    ) -> Callable[[], None]:
        """Subscribe an entity callback to specific topics, connection-only (()), or all (None)."""
        if topics is None:
            self._global_listeners.add(listener)

            def _remove_global() -> None:
                self._global_listeners.discard(listener)

            return _remove_global

        if not topics:
            self._connection_listeners.add(listener)

            def _remove_connection() -> None:
                self._connection_listeners.discard(listener)

            return _remove_connection

        for topic in topics:
            self._listeners.setdefault(topic, set()).add(listener)

        def _remove() -> None:
            for topic in topics:
                bucket = self._listeners.get(topic)
                if bucket is not None:
                    bucket.discard(listener)

        return _remove

    def _notify_topic(self, topic: str) -> None:
        for listener in tuple(self._listeners.get(topic, ())):
            listener()
        for listener in tuple(self._global_listeners):
            listener()

    def _notify_all(self) -> None:
        seen: set[Listener] = set()
        for bucket in self._listeners.values():
            for listener in tuple(bucket):
                if listener not in seen:
                    seen.add(listener)
                    listener()
        for listener in tuple(self._connection_listeners):
            if listener not in seen:
                seen.add(listener)
                listener()
        for listener in tuple(self._global_listeners):
            if listener not in seen:
                seen.add(listener)
                listener()

    def get_topic(self, topic: str) -> Any:
        return self.data.get(topic)

    def get_field(self, topic: str, field: str, default: Any = None) -> Any:
        record = self.data.get(topic)
        if isinstance(record, Mapping):
            return record.get(field, default)
        return default

    def _field_metadata(self, topic: str, field: str | None = None) -> Mapping[str, Any] | None:
        collections = (
            self.owner_contracts.get("config_schemas"),
            self.owner_contracts.get("topic_schemas"),
        )
        for schemas in collections:
            if not isinstance(schemas, list):
                continue
            for schema in schemas:
                if not isinstance(schema, Mapping) or schema.get("topic") != topic:
                    continue
                if field is None:
                    meta = schema.get("root_metadata")
                else:
                    meta = (schema.get("field_metadata") or {}).get(field)
                if isinstance(meta, Mapping):
                    return meta
        return None

    def field_availability(self, topic: str, field: str | None = None) -> Mapping[str, Any] | None:
        """Read live gateway-evaluated `availability` (`status`, `reason`, `dependency`)."""
        meta = self._field_metadata(topic, field)
        if meta is None:
            return None
        availability = meta.get("availability")
        return availability if isinstance(availability, Mapping) else None

    def field_choices(self, topic: str, field: str | None = None) -> list[tuple[Any, str]]:
        """Read `(wire_value, label)` pairs from `/api/v1/contracts` metadata.

        Searches both `config_schemas` and `topic_schemas` and combines `offered_choices`
        and `dynamic_choices.choices`.
        """
        meta = self._field_metadata(topic, field)
        if meta is None:
            return []
        raw_lists: list[list[Any]] = []
        offered = meta.get("offered_choices")
        if isinstance(offered, list):
            raw_lists.append(offered)
        dynamic = meta.get("dynamic_choices")
        if isinstance(dynamic, Mapping) and isinstance(dynamic.get("choices"), list):
            raw_lists.append(dynamic["choices"])
        result: list[tuple[Any, str]] = []
        seen_values: list[Any] = []
        for choices in raw_lists:
            for item in choices:
                if not isinstance(item, Mapping) or item.get("disabled"):
                    continue
                value = item.get("value")
                if value is None or any(
                    type(existing) is type(value) and existing == value for existing in seen_values
                ):
                    continue
                seen_values.append(value)
                label = str(item.get("label") or value)
                result.append((value, label))
        return result

    def field_range(
        self, topic: str, field: str
    ) -> tuple[float | None, float | None, float | None]:
        """Read `(minimum, maximum, increment)` from `/api/v1/contracts` field rules."""
        schemas = self.owner_contracts.get("config_schemas")
        if not isinstance(schemas, list):
            return (None, None, None)
        for schema in schemas:
            if not isinstance(schema, Mapping) or schema.get("topic") != topic:
                continue
            rules = (schema.get("fields") or {}).get(field)
            if isinstance(rules, Mapping):
                return (rules.get("minimum"), rules.get("maximum"), rules.get("increment"))
        return (None, None, None)

    def _require_client(self) -> AsyncVoidVideoClient:
        if self.client is None:
            raise HomeAssistantError("VoidVideo client is not initialized")
        return self.client

    async def async_patch_setting(self, section: str, patch: Mapping[str, Any]) -> dict[str, Any]:
        """Patch a configuration section through the processor HTTP API."""
        client = self._require_client()
        try:
            return await client.patch_section(section, patch)
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Failed to update {section}: {err}") from err

    async def async_setting_slot(self, operation: str, slot: int, name: str = "") -> dict[str, Any]:
        """Invoke `service/setting-slots/mutate` (`select`, `save`, `load`, `clear`, `rename`)."""
        client = self._require_client()
        try:
            return await client.request_action(setting_slot_action(operation, slot, name))
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Setting slot {operation} failed: {err}") from err

    async def async_select_plugin_slot(self, slot_id: str, selected: str) -> dict[str, Any]:
        """Switch an exclusive plugin slot (for example `tone_mapping`)."""
        client = self._require_client()
        try:
            return await client.request_action(plugin_slot_action(slot_id, selected))
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Plugin slot {slot_id} change failed: {err}") from err

    async def async_select_screen_preset(self, preset_id: str) -> dict[str, Any]:
        """Select a Screen Preset by ID."""
        client = self._require_client()
        try:
            return await client.select_screen_preset(preset_id)
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Screen preset selection failed: {err}") from err

    async def async_power_action(self, action: str) -> dict[str, Any]:
        """Invoke `service/system/power` (`restart`, `shutdown`, or `quit`)."""
        client = self._require_client()
        try:
            return await client.request_action(power_action(action))
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Power action '{action}' failed: {err}") from err

    async def async_post_command(self, category: str, action: str) -> dict[str, Any]:
        """Dispatch a `POST /api/v1/actions/{category}/{action}` command."""
        client = self._require_client()
        try:
            return await client.post_command(category, action)
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Command {category}/{action} failed: {err}") from err

    async def async_core_command(self, topic: str, payload: Any = None) -> dict[str, Any]:
        """Publish a core command topic through `POST /api/v1/actions`."""
        client = self._require_client()
        try:
            return await client.request_action(core_command_action(topic, payload))
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Core command '{topic}' failed: {err}") from err

    async def async_invoke_action(self, action: Mapping[str, Any]) -> dict[str, Any]:
        """Dispatch a raw owner action through `POST /api/v1/actions`."""
        client = self._require_client()
        try:
            return await client.request_action(action)
        except (TransportError, ProtocolError) as err:
            raise HomeAssistantError(f"Owner action failed: {err}") from err

    async def async_reevaluate_display_mode(self) -> Any:
        """Re-evaluate the active output display mode."""
        client = self._require_client()
        try:
            return await client.default.reevaluate_display_mode()
        except (TransportError, ProtocolError, SDKError) as err:
            raise HomeAssistantError(f"Re-evaluate display mode failed: {err}") from err

    async def async_reset_display_gamma(self) -> Any:
        """Reset the display gamma ramp to linear."""
        client = self._require_client()
        try:
            return await client.default.reset_display_gamma_ramp()
        except (TransportError, ProtocolError, SDKError) as err:
            raise HomeAssistantError(f"Reset display gamma failed: {err}") from err

    async def async_reload_plugins(self) -> Any:
        """Reload loaded processor plugins."""
        client = self._require_client()
        try:
            return await client.default.reload_plugins()
        except (TransportError, ProtocolError, SDKError) as err:
            raise HomeAssistantError(f"Reload plugins failed: {err}") from err

    async def async_set_display_mode(self, width: int, height: int, refresh_rate: float) -> Any:
        """Request an explicit output display resolution and refresh rate."""
        client = self._require_client()
        try:
            return await client.default.set_display_mode(
                body=DisplayMode(width=width, height=height, refresh_rate=refresh_rate)
            )
        except (TransportError, ProtocolError, SDKError) as err:
            raise HomeAssistantError(f"Set display mode failed: {err}") from err
