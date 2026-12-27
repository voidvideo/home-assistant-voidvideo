"""Tests for config flow, Zeroconf discovery, Bearer auth, and real client integration."""

from __future__ import annotations

import asyncio
import importlib.util
import json
import types
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, patch

import pytest

from tests.test_entities import _install_ha_stubs

try:
    import aiohttp as _aiohttp  # noqa: F401
    import voidvideo_client.validation as _vc_val  # noqa: F401

    HAS_REAL_CLIENT = True
except ImportError:
    HAS_REAL_CLIENT = False

_install_ha_stubs()

from voidvideo_client import ProtocolError, TransportError  # noqa: E402

from custom_components.voidvideo import config_flow  # noqa: E402
from custom_components.voidvideo.binary_sensor import (  # noqa: E402
    BINARY_SENSORS,
    VoidVideoBinarySensor,
)
from custom_components.voidvideo.const import (  # noqa: E402
    CONF_API_TOKEN,
    CONF_USE_TLS,
    TOPIC_DIAG_STATS,
    TOPIC_SIGNAL_PRESENT,
)
from custom_components.voidvideo.coordinator import VoidVideoCoordinator  # noqa: E402
from custom_components.voidvideo.sensor import SENSORS, VoidVideoSensor  # noqa: E402


class _TestableConfigFlow(config_flow.VoidVideoConfigFlow):
    """Config flow harness capturing Home Assistant flow responses."""

    def __init__(self, reconfigure_entry: Any = None) -> None:
        super().__init__()
        self.hass = types.SimpleNamespace()
        self.context: dict[str, Any] = {}
        self.unique_id: str | None = None
        self.aborted_updates: dict[str, Any] | None = None
        self._reconfigure_entry = reconfigure_entry

    async def async_set_unique_id(self, unique_id: str | None = None) -> None:
        self.unique_id = unique_id

    def _abort_if_unique_id_configured(self, updates: dict[str, Any] | None = None) -> None:
        self.aborted_updates = updates

    def _get_reconfigure_entry(self) -> Any:
        return self._reconfigure_entry

    def async_show_form(self, **kwargs: Any) -> dict[str, Any]:
        return {"type": "form", **kwargs}

    def async_create_entry(self, *, title: str, data: dict[str, Any]) -> dict[str, Any]:
        return {"type": "create_entry", "title": title, "data": data}

    def async_update_reload_and_abort(
        self, entry: Any, *, data_updates: dict[str, Any]
    ) -> dict[str, Any]:
        return {"type": "abort", "reason": "reconfigure_successful", "data_updates": data_updates}


@pytest.mark.asyncio
async def test_user_flow_success_and_error_mapping() -> None:
    flow = _TestableConfigFlow()
    with patch.object(
        config_flow,
        "_validate_connection",
        new=AsyncMock(
            return_value={
                "unique_id": "hash-abc",
                "base_url": "http://10.0.0.10:9100",
                "auth_required": True,
            }
        ),
    ) as validate:
        result = await flow.async_step_user(
            {
                "host": " 10.0.0.10 ",
                "port": 9100,
                CONF_USE_TLS: False,
                CONF_API_TOKEN: " my-token ",
                "name": "Theater",
            }
        )
    validate.assert_awaited_once_with(flow.hass, "10.0.0.10", 9100, False, "my-token")
    assert flow.unique_id == "hash-abc"
    assert result == {
        "type": "create_entry",
        "title": "Theater",
        "data": {
            "host": "10.0.0.10",
            "port": 9100,
            CONF_USE_TLS: False,
            CONF_API_TOKEN: "my-token",
        },
    }

    for exc, expected_error in (
        (config_flow._AuthError("401"), "invalid_auth"),
        (TransportError("connection refused"), "cannot_connect"),
        (ProtocolError("bad health"), "invalid_response"),
    ):
        err_flow = _TestableConfigFlow()
        with patch.object(config_flow, "_validate_connection", new=AsyncMock(side_effect=exc)):
            res = await err_flow.async_step_user(
                {"host": "10.0.0.10", "port": 9100, CONF_USE_TLS: False, CONF_API_TOKEN: ""}
            )
        assert res["type"] == "form"
        assert res["errors"] == {"base": expected_error}


@pytest.mark.asyncio
async def test_zeroconf_discovery_and_reconfigure_flow() -> None:
    flow = _TestableConfigFlow()
    discovery = types.SimpleNamespace(
        host="192.168.1.54",
        port=9100,
        name="Living Room VoidVideo._voidvideo._tcp.local.",
        properties={"device_hash": "dev-42", "auth_required": "true"},
    )
    confirm_form = await flow.async_step_zeroconf(discovery)
    assert flow.unique_id == "dev-42"
    assert confirm_form["type"] == "form"
    assert confirm_form["step_id"] == "zeroconf_confirm"
    assert flow.context["title_placeholders"] == {
        "name": "Living Room VoidVideo",
        "host": "192.168.1.54",
    }

    with patch.object(
        config_flow,
        "_validate_connection",
        new=AsyncMock(
            return_value={
                "unique_id": "dev-42",
                "base_url": "http://192.168.1.54:9100",
                "auth_required": True,
            }
        ),
    ) as validate:
        created = await flow.async_step_zeroconf_confirm(
            {"name": "Living Room", CONF_API_TOKEN: "zc-secret"}
        )
    validate.assert_awaited_once_with(flow.hass, "192.168.1.54", 9100, False, "zc-secret")
    assert created == {
        "type": "create_entry",
        "title": "Living Room",
        "data": {
            "host": "192.168.1.54",
            "port": 9100,
            CONF_USE_TLS: False,
            CONF_API_TOKEN: "zc-secret",
        },
    }

    existing_entry = types.SimpleNamespace(
        data={"host": "192.168.1.54", "port": 9100, CONF_USE_TLS: False, CONF_API_TOKEN: ""}
    )
    reconfig = _TestableConfigFlow(reconfigure_entry=existing_entry)
    with patch.object(
        config_flow,
        "_validate_connection",
        new=AsyncMock(
            return_value={
                "unique_id": "dev-42",
                "base_url": "https://192.168.1.60:9443",
                "auth_required": True,
            }
        ),
    ):
        updated = await reconfig.async_step_reconfigure(
            {
                "host": "192.168.1.60",
                "port": 9443,
                CONF_USE_TLS: True,
                CONF_API_TOKEN: "rotated-token",
            }
        )
    assert updated == {
        "type": "abort",
        "reason": "reconfigure_successful",
        "data_updates": {
            "host": "192.168.1.60",
            "port": 9443,
            CONF_USE_TLS: True,
            CONF_API_TOKEN: "rotated-token",
        },
    }


@pytest.mark.skipif(not HAS_REAL_CLIENT, reason="real voidvideo_client package not installed")
@pytest.mark.asyncio
async def test_validate_connection_and_coordinator_against_loopback_http_ws() -> None:
    import aiohttp
    from aiohttp import web
    from voidvideo_client.validation import Contracts

    expected_token = "theater-token-99"
    contracts = Contracts()
    pkg_root = Path(importlib.util.find_spec("voidvideo_client").origin).parent
    openapi_doc = json.loads((pkg_root / "generated/openapi.json").read_text(encoding="utf-8"))
    asyncapi_doc = json.loads((pkg_root / "generated/asyncapi.json").read_text(encoding="utf-8"))
    ws_queries: list[str] = []
    ws_auth_headers: list[str | None] = []

    def _authorized(request: web.Request) -> bool:
        return request.headers.get("Authorization") == f"Bearer {expected_token}"

    async def handle_health(_request: web.Request) -> web.Response:
        return web.json_response(
            {"status": "ok", "device_hash": "hash-loopback-1", "auth_required": True}
        )

    async def handle_openapi(request: web.Request) -> web.Response:
        if not _authorized(request):
            return web.json_response({"code": "unauthorized"}, status=401)
        return web.json_response(openapi_doc)

    async def handle_asyncapi(request: web.Request) -> web.Response:
        if not _authorized(request):
            return web.json_response({"code": "unauthorized"}, status=401)
        return web.json_response(asyncapi_doc)

    async def handle_contracts(request: web.Request) -> web.Response:
        if not _authorized(request):
            return web.json_response({"code": "unauthorized"}, status=401)
        return web.json_response({"config_schemas": [], "topic_schemas": []})

    def _schema_example(schema: dict[str, Any], schemas: dict[str, Any]) -> Any:
        if "$ref" in schema:
            name = schema["$ref"].rsplit("/", 1)[-1]
            return _schema_example(schemas[name], schemas)
        if "enum" in schema:
            return schema["enum"][0]
        kind = schema.get("type")
        if kind == "object":
            return {k: _schema_example(v, schemas) for k, v in schema.get("properties", {}).items()}
        if kind == "array":
            return [
                _schema_example(schema["items"], schemas) for _ in range(schema.get("minItems", 0))
            ]
        if kind == "boolean":
            return False
        if kind == "integer":
            return 0
        if kind == "number":
            return 0.0
        if kind == "string":
            return "0" if schema.get("pattern") in ("^[0-9]+$", "^-?[0-9]+$") else ""
        return None

    schemas = asyncapi_doc["components"]["schemas"]
    valid_stats = _schema_example(schemas["Topic.diagnostics.stats"], schemas)
    valid_stats["render_fps"] = 59.94
    valid_stats["dropped_frames"] = "7"
    valid_stats["latency_ms"] = 14.2

    async def handle_ws(request: web.Request) -> web.StreamResponse:
        if not _authorized(request):
            return web.json_response({"code": "unauthorized"}, status=401)
        ws_queries.append(request.query_string)
        ws_auth_headers.append(request.headers.get("Authorization"))
        ws = web.WebSocketResponse()
        await ws.prepare(request)
        await ws.send_json(
            {
                "type": "state.snapshot",
                "topic": TOPIC_SIGNAL_PRESENT,
                "data": True,
            }
        )
        await ws.send_json(
            {
                "type": "state.snapshot",
                "topic": TOPIC_DIAG_STATS,
                "data": valid_stats,
            }
        )
        await ws.send_json({"type": "sync.complete"})
        async for _ in ws:
            pass
        return ws

    app = web.Application()
    app.router.add_get("/api/v1/health", handle_health)
    app.router.add_get("/openapi.json", handle_openapi)
    app.router.add_get("/asyncapi.json", handle_asyncapi)
    app.router.add_get("/api/v1/contracts", handle_contracts)
    app.router.add_get("/api/v1/ws", handle_ws)
    app.router.add_get("/ws", handle_ws)

    runner = web.AppRunner(app)
    await runner.setup()
    site = web.TCPSite(runner, "127.0.0.1", 0)
    await site.start()
    port = site._server.sockets[0].getsockname()[1]  # type: ignore[union-attr]

    loop = asyncio.get_running_loop()

    async def run_in_executor(fn: Any, *args: Any) -> Any:
        return await loop.run_in_executor(None, fn, *args)

    hass = types.SimpleNamespace(
        bus=types.SimpleNamespace(async_fire=lambda *_a, **_k: None),
        async_add_executor_job=run_in_executor,
        async_create_task=lambda coro: asyncio.create_task(coro),
    )

    try:
        async with aiohttp.ClientSession() as session:
            with (
                patch.object(config_flow, "async_get_clientsession", return_value=session),
                patch(
                    "custom_components.voidvideo.coordinator.async_get_clientsession",
                    return_value=session,
                ),
            ):
                # Missing token must be rejected with _AuthError.
                with pytest.raises(config_flow._AuthError):
                    await config_flow._validate_connection(hass, "127.0.0.1", port, False, None)

                # Wrong token must also be rejected with _AuthError (HTTP 401).
                with pytest.raises(config_flow._AuthError):
                    await config_flow._validate_connection(hass, "127.0.0.1", port, False, "wrong")

                # Valid token succeeds and extracts device_hash.
                info = await config_flow._validate_connection(
                    hass, "127.0.0.1", port, False, expected_token
                )
                assert info["unique_id"] == "hash-loopback-1"
                assert info["auth_required"] is True

                # Real VoidVideoCoordinator connects, hydrates, and coerces u64 string counters.
                entry = types.SimpleNamespace(
                    entry_id="loopback-1",
                    unique_id="hash-loopback-1",
                    title="Loopback",
                    data={
                        "host": "127.0.0.1",
                        "port": port,
                        CONF_USE_TLS: False,
                        CONF_API_TOKEN: expected_token,
                    },
                    options={"telemetry_interval": 0.5, "emit_scene_events": False},
                    async_create_background_task=lambda _h, coro, name=None: asyncio.create_task(
                        coro, name=name
                    ),
                )
                coord = VoidVideoCoordinator(hass, entry)
                try:
                    await coord.async_start()
                    assert coord.connected is True
                    assert ws_auth_headers[-1] == f"Bearer {expected_token}"
                    assert "topics=" in ws_queries[-1]
                    dropped_desc = next(s for s in SENSORS if s.key == "dropped_frames")
                    dropped = VoidVideoSensor(coord, dropped_desc)
                    assert dropped.native_value == 7
                    assert type(dropped.native_value) is int
                    sig_desc = next(b for b in BINARY_SENSORS if b.key == "signal_present")
                    assert VoidVideoBinarySensor(coord, sig_desc).is_on is True
                    assert contracts is not None
                finally:
                    await coord.async_stop()
    finally:
        await runner.cleanup()
