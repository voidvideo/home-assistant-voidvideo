"""Tests for coordinator real-time events, throttling, and entity state/actions."""

from __future__ import annotations

import sys
import types
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock

import pytest


def _install_ha_stubs() -> None:
    """Install minimal Home Assistant stubs so unit tests run fast without HA Core."""
    if "homeassistant" in sys.modules:
        return

    ha = types.ModuleType("homeassistant")
    sys.modules["homeassistant"] = ha

    # const
    const = types.ModuleType("homeassistant.const")

    class Platform(str):
        BINARY_SENSOR = "binary_sensor"
        SENSOR = "sensor"
        SELECT = "select"
        SWITCH = "switch"
        NUMBER = "number"
        BUTTON = "button"
        REMOTE = "remote"

    class EntityCategory(str):
        CONFIG = "config"
        DIAGNOSTIC = "diagnostic"

    class UnitOfFrequency:
        HERTZ = "Hz"

    class UnitOfTime:
        MILLISECONDS = "ms"

    const.Platform = Platform
    const.EntityCategory = EntityCategory
    const.UnitOfFrequency = UnitOfFrequency
    const.UnitOfTime = UnitOfTime
    const.CONF_HOST = "host"
    const.CONF_PORT = "port"
    const.CONF_NAME = "name"
    sys.modules["homeassistant.const"] = const

    # exceptions
    exc = types.ModuleType("homeassistant.exceptions")

    class HomeAssistantError(Exception):
        pass

    class ConfigEntryNotReady(HomeAssistantError):
        pass

    exc.HomeAssistantError = HomeAssistantError
    exc.ConfigEntryNotReady = ConfigEntryNotReady
    sys.modules["homeassistant.exceptions"] = exc

    # core
    core = types.ModuleType("homeassistant.core")
    core.HomeAssistant = Any
    core.ServiceCall = Any
    core.callback = lambda fn: fn
    sys.modules["homeassistant.core"] = core

    # config_entries
    ce = types.ModuleType("homeassistant.config_entries")

    class ConfigEntry:
        def __class_getitem__(cls, item: Any) -> type:
            return cls

    class ConfigFlow:
        def __init_subclass__(cls, **kwargs: Any) -> None:
            pass

    class OptionsFlow:
        pass

    ce.ConfigEntry = ConfigEntry
    ce.ConfigFlow = ConfigFlow
    ce.ConfigFlowResult = dict
    ce.OptionsFlow = OptionsFlow
    sys.modules["homeassistant.config_entries"] = ce

    # helpers
    helpers = types.ModuleType("homeassistant.helpers")
    sys.modules["homeassistant.helpers"] = helpers

    aiohttp_mod = types.ModuleType("homeassistant.helpers.aiohttp_client")
    aiohttp_mod.async_get_clientsession = lambda hass: None
    sys.modules["homeassistant.helpers.aiohttp_client"] = aiohttp_mod

    cv_mod = types.ModuleType("homeassistant.helpers.config_validation")
    cv_mod.string = str
    sys.modules["homeassistant.helpers.config_validation"] = cv_mod
    helpers.config_validation = cv_mod

    dr_mod = types.ModuleType("homeassistant.helpers.device_registry")
    dr_mod.DeviceInfo = dict
    sys.modules["homeassistant.helpers.device_registry"] = dr_mod

    ent_mod = types.ModuleType("homeassistant.helpers.entity")

    class Entity:
        def async_on_remove(self, func: Any) -> None:
            pass

        def async_write_ha_state(self) -> None:
            pass

    ent_mod.Entity = Entity
    sys.modules["homeassistant.helpers.entity"] = ent_mod

    ep_mod = types.ModuleType("homeassistant.helpers.entity_platform")
    ep_mod.AddEntitiesCallback = Any
    sys.modules["homeassistant.helpers.entity_platform"] = ep_mod

    # components
    comp = types.ModuleType("homeassistant.components")
    sys.modules["homeassistant.components"] = comp

    @dataclass(frozen=True, kw_only=True)
    class EntityDescription:
        key: str
        name: str | None = None
        icon: str | None = None
        device_class: Any = None
        entity_category: Any = None
        native_unit_of_measurement: Any = None
        state_class: Any = None
        mode: Any = None
        entity_registry_enabled_default: bool = True

    bs = types.ModuleType("homeassistant.components.binary_sensor")
    bs.BinarySensorDeviceClass = types.SimpleNamespace(CONNECTIVITY="connectivity", UPDATE="update")
    bs.BinarySensorEntity = type("BinarySensorEntity", (), {})
    bs.BinarySensorEntityDescription = EntityDescription
    sys.modules["homeassistant.components.binary_sensor"] = bs

    sens = types.ModuleType("homeassistant.components.sensor")
    sens.SensorEntity = type("SensorEntity", (), {})
    sens.SensorEntityDescription = EntityDescription
    sens.SensorStateClass = types.SimpleNamespace(
        MEASUREMENT="measurement", TOTAL_INCREASING="total_increasing"
    )
    sys.modules["homeassistant.components.sensor"] = sens

    sel = types.ModuleType("homeassistant.components.select")
    sel.SelectEntity = type("SelectEntity", (), {})
    sys.modules["homeassistant.components.select"] = sel

    sw = types.ModuleType("homeassistant.components.switch")
    sw.SwitchEntity = type("SwitchEntity", (), {})
    sw.SwitchEntityDescription = EntityDescription
    sys.modules["homeassistant.components.switch"] = sw

    num = types.ModuleType("homeassistant.components.number")
    num.NumberEntity = type("NumberEntity", (), {})
    num.NumberEntityDescription = EntityDescription
    num.NumberMode = types.SimpleNamespace(BOX="box", SLIDER="slider")
    sys.modules["homeassistant.components.number"] = num

    btn = types.ModuleType("homeassistant.components.button")
    btn.ButtonDeviceClass = types.SimpleNamespace(RESTART="restart")
    btn.ButtonEntity = type("ButtonEntity", (), {})
    btn.ButtonEntityDescription = EntityDescription
    sys.modules["homeassistant.components.button"] = btn

    rem = types.ModuleType("homeassistant.components.remote")
    rem.ATTR_DELAY_SECS = "delay_secs"
    rem.ATTR_NUM_REPEATS = "num_repeats"
    rem.DEFAULT_DELAY_SECS = 0.0
    rem.DEFAULT_NUM_REPEATS = 1
    rem.RemoteEntity = type("RemoteEntity", (), {})
    sys.modules["homeassistant.components.remote"] = rem

    # Use the real voidvideo_client package when installed; otherwise install stubs
    # so standalone lint/unit CI can run before a new PyPI release is published.
    try:
        import voidvideo_client  # noqa: F401
    except ImportError:
        pass
    if "voidvideo_client" not in sys.modules:
        vc = types.ModuleType("voidvideo_client")

        class ProtocolError(Exception):
            pass

        class TransportError(Exception):
            pass

        vc.AsyncVoidVideoClient = object
        vc.ProtocolError = ProtocolError
        vc.TransportError = TransportError
        sys.modules["voidvideo_client"] = vc

        gen = types.ModuleType("voidvideo_client.generated")
        http_mod = types.ModuleType("voidvideo_client.generated.http")
        err_mod = types.ModuleType("voidvideo_client.generated.http.errors")

        class SDKError(Exception):
            pass

        err_mod.SDKError = SDKError

        models_mod = types.ModuleType("voidvideo_client.generated.models")

        @dataclass
        class DisplayMode:
            width: int
            height: int
            refresh_rate: float

        models_mod.DisplayMode = DisplayMode

        sys.modules["voidvideo_client.generated"] = gen
        sys.modules["voidvideo_client.generated.http"] = http_mod
        sys.modules["voidvideo_client.generated.http.errors"] = err_mod
        sys.modules["voidvideo_client.generated.models"] = models_mod


_install_ha_stubs()

from custom_components.voidvideo.binary_sensor import BINARY_SENSORS, VoidVideoBinarySensor  # noqa: E402
from custom_components.voidvideo.button import BUTTONS, VoidVideoButton  # noqa: E402
from custom_components.voidvideo.const import (  # noqa: E402
    EVENT_VOIDVIDEO,
    TOPIC_CONFIG_DISPLAY,
    TOPIC_CONFIG_HDR,
    TOPIC_CONFIG_LUT,
    TOPIC_CONFIG_TONE_MAPPING_SLOT,
    TOPIC_CONFIG_VIDEO,
    TOPIC_DIAG_BLACKBARS,
    TOPIC_DIAG_STATS,
    TOPIC_DISPLAY,
    TOPIC_RENDER,
    TOPIC_SCREEN_PRESETS,
    TOPIC_SETTING_SLOTS,
    TOPIC_SIGNAL_ASPECT_RATIO,
    TOPIC_SIGNAL_CONTENT,
    TOPIC_SYSTEM,
    TOPIC_SYSTEM_POWER,
    TOPIC_UPDATE,
)
from custom_components.voidvideo.coordinator import VoidVideoCoordinator  # noqa: E402
from custom_components.voidvideo.number import NUMBERS, VoidVideoNumber  # noqa: E402
from custom_components.voidvideo.remote import VoidVideoRemote  # noqa: E402
from custom_components.voidvideo.select import (  # noqa: E402
    CONFIG_SELECTS,
    VoidVideoConfigSelect,
    VoidVideoPluginSlotSelect,
    VoidVideoScreenPresetSelect,
    VoidVideoSettingSlotSelect,
)
from custom_components.voidvideo.sensor import SENSORS, VoidVideoSensor  # noqa: E402
from custom_components.voidvideo.services import ALL_SERVICES, async_register_services  # noqa: E402
from custom_components.voidvideo.switch import SWITCHES, VoidVideoSwitch  # noqa: E402


class _FakeBus:
    def __init__(self) -> None:
        self.events: list[tuple[str, dict[str, Any]]] = []

    def async_fire(self, event_type: str, data: dict[str, Any]) -> None:
        self.events.append((event_type, data))


def _make_coordinator() -> tuple[VoidVideoCoordinator, _FakeBus]:
    bus = _FakeBus()
    hass = types.SimpleNamespace(bus=bus, async_create_task=lambda coro: coro.close())
    entry = types.SimpleNamespace(
        entry_id="entry-1",
        unique_id="dev-hash-123",
        title="Theater VoidVideo",
        data={"host": "10.0.0.50", "port": 9100, "use_tls": False},
        options={"telemetry_interval": 1.0, "emit_scene_events": False},
    )
    coord = VoidVideoCoordinator(hass, entry)
    coord.connected = True
    coord.client = types.SimpleNamespace(
        patch_section=AsyncMock(return_value={"status": "committed"}),
        request_action=AsyncMock(return_value={"status": "ok"}),
        post_command=AsyncMock(return_value={"status": "accepted"}),
        select_screen_preset=AsyncMock(return_value={"status": "committed"}),
        default=types.SimpleNamespace(
            reevaluate_display_mode=AsyncMock(return_value={"status": "ok", "message": "done"}),
            reset_display_gamma_ramp=AsyncMock(return_value={"status": "accepted"}),
            reload_plugins=AsyncMock(return_value={"status": "ok", "reload": "complete"}),
            set_display_mode=AsyncMock(return_value={"status": "ok", "message": "mode set"}),
        ),
    )
    coord.owner_contracts = {
        "config_schemas": [
            {
                "topic": TOPIC_CONFIG_HDR,
                "field_metadata": {
                    "output_primaries": {
                        "offered_choices": [
                            {"value": "bt709", "label": "BT.709"},
                            {"value": "bt2020", "label": "BT.2020"},
                        ],
                        "availability": {
                            "status": "inapplicable",
                            "reason": "condition_not_met:config/lut.enabled",
                            "dependency": "config/lut",
                        },
                    }
                },
            },
            {
                "topic": TOPIC_CONFIG_VIDEO,
                "field_metadata": {
                    "frame_mixer": {
                        "offered_choices": [],
                        "dynamic_choices": {
                            "choices": [
                                {"value": "none", "label": "None"},
                                {"value": "oversample", "label": "Oversample"},
                            ]
                        },
                        "availability": {"status": "ready"},
                    }
                },
            },
            {
                "topic": TOPIC_CONFIG_DISPLAY,
                "fields": {"white_level": {"minimum": 10.0, "maximum": 10000.0, "increment": 1.0}},
            },
        ],
        "topic_schemas": [
            {
                "topic": TOPIC_CONFIG_TONE_MAPPING_SLOT,
                "root_metadata": {
                    "offered_choices": [
                        {"value": "clip", "label": "Clip"},
                    ],
                    "dynamic_choices": {
                        "choices": [
                            {
                                "value": "net.voidvideo.tonemap.bright",
                                "label": "Void Bright",
                            },
                        ]
                    },
                },
            }
        ],
    }
    coord.data = {
        TOPIC_SIGNAL_CONTENT: {
            "eotf_type": "pq",
            "lldv_active": False,
            "frame_width": 3840,
            "frame_height": 2160,
            "frame_rate": 23.976,
            "source_primaries": "bt2020",
            "target_primaries": "bt2020",
            "source_peak_nits": 1000.0,
        },
        TOPIC_SIGNAL_ASPECT_RATIO: {
            "snap_aspect_ratio": 2.39,
            "measured_aspect_ratio": 2.388,
            "snap_value_valid": True,
            "measured_value_valid": True,
            "locked": True,
            "frame_width": 3840,
            "frame_height": 2160,
        },
        TOPIC_DIAG_BLACKBARS: {
            "top": 276,
            "bottom": 276,
            "left": 0,
            "right": 0,
            "content_width": 3840,
            "content_height": 1608,
            "locked": True,
        },
        TOPIC_SETTING_SLOTS: {
            "active_slot": 1,
            "populated": [0, 1],
            "slots": [
                {"slot": 0, "name": ""},
                {"slot": 1, "name": "HDR Movies", "upscaler": "ewa_lanczos"},
            ],
        },
        TOPIC_SCREEN_PRESETS: {
            "selected_id": "scope",
            "current": {"id": "scope", "name": "2.39 Scope"},
            "presets": [
                {"id": "flat", "name": "16:9 Flat"},
                {"id": "scope", "name": "2.39 Scope"},
            ],
        },
        TOPIC_DISPLAY: {
            "name": "JVC NZ9",
            "hdr_enabled": True,
            "hdr_supported": True,
            "current_mode": {"width": 3840, "height": 2160, "refresh_rate": 23.976},
        },
        TOPIC_RENDER: {
            "display_lut_active": True,
            "display_lut_status": "Active",
            "source_transfer": "bt1886",
            "target_transfer": "gamma22",
        },
        TOPIC_CONFIG_LUT: {"enabled": True},
        TOPIC_CONFIG_HDR: {"output_primaries": "bt2020", "tone_exposure": 1.0},
        TOPIC_CONFIG_DISPLAY: {
            "white_level": 120.0,
            "black_level": 0.01,
            "hdr_output_enabled": True,
        },
        TOPIC_CONFIG_VIDEO: {"deband_enabled": False, "frame_mixer": "oversample"},
        TOPIC_CONFIG_TONE_MAPPING_SLOT: "net.voidvideo.tonemap.bright",
        TOPIC_UPDATE: {"channel": "develop", "update_pending": False, "available_updates": 0},
        # Wire u64 counters (such as dropped_frames) serialize as decimal strings in JSON.
        TOPIC_DIAG_STATS: {"render_fps": 23.976, "dropped_frames": "2", "latency_ms": 18.4},
        TOPIC_SYSTEM_POWER: {
            "active": None,
            "restart": {"permission": "allowed"},
            "shutdown": {"permission": "denied"},
        },
    }
    return coord, bus


def test_sensors_and_binary_sensors_reflect_live_state() -> None:
    coord, _ = _make_coordinator()
    bs = {d.key: VoidVideoBinarySensor(coord, d) for d in BINARY_SENSORS}
    assert bs["signal_present"].is_on is True
    assert bs["hdr_active"].is_on is True
    assert bs["lldv_active"].is_on is False
    assert bs["aspect_ratio_locked"].is_on is True
    assert bs["display_lut_active"].is_on is True

    sensors = {d.key: VoidVideoSensor(coord, d) for d in SENSORS}
    assert sensors["signal_format"].native_value == "HDR10 (PQ)"
    assert sensors["signal_resolution"].native_value == "3840x2160"
    assert sensors["detected_aspect_ratio"].native_value == 2.39
    assert sensors["aspect_ratio_label"].native_value == "2.39 (Scope)"
    assert sensors["detected_aspect_ratio"].extra_state_attributes["crop_top"] == 276
    assert sensors["active_setting_slot"].native_value == "Slot 1 (HDR Movies)"
    assert sensors["active_screen_preset"].native_value == "2.39 Scope"
    assert sensors["output_display_mode"].native_value == "3840x2160 @ 23.976 Hz"
    assert sensors["dropped_frames"].native_value == 2
    assert type(sensors["dropped_frames"].native_value) is int


@pytest.mark.asyncio
async def test_selects_switches_numbers_buttons_and_remote() -> None:
    coord, _ = _make_coordinator()

    # Setting Slot select shows custom name and dispatches mutate action
    slot_sel = VoidVideoSettingSlotSelect(coord)
    assert slot_sel.current_option == "Slot 1 · HDR Movies"
    await slot_sel.async_select_option("Slot 0")
    coord.client.request_action.assert_awaited()

    # Screen Preset select
    preset_sel = VoidVideoScreenPresetSelect(coord)
    assert preset_sel.current_option == "2.39 Scope"
    await preset_sel.async_select_option("16:9 Flat")
    coord.client.select_screen_preset.assert_awaited_with("flat")

    # HDR Output Primaries is unavailable while Display LUT is enabled (and exposes lock reason)
    hdr_prim_spec = next(s for s in CONFIG_SELECTS if s.key == "hdr_output_primaries")
    hdr_prim = VoidVideoConfigSelect(coord, hdr_prim_spec)
    assert hdr_prim.available is False
    assert hdr_prim.extra_state_attributes["availability_status"] == "inapplicable"
    assert (
        hdr_prim.extra_state_attributes["availability_reason"]
        == "condition_not_met:config/lut.enabled"
    )
    coord.data[TOPIC_CONFIG_LUT]["enabled"] = False
    coord.owner_contracts["config_schemas"][0]["field_metadata"]["output_primaries"][
        "availability"
    ] = {"status": "ready"}
    assert hdr_prim.available is True
    assert hdr_prim.current_option == "BT.2020"
    await hdr_prim.async_select_option("BT.709")
    coord.client.patch_section.assert_awaited_with("hdr", {"output_primaries": "bt709"})

    # Switch & Number
    deband_desc = next(s for s in SWITCHES if s.key == "deband_enabled")
    deband = VoidVideoSwitch(coord, deband_desc)
    assert deband.is_on is False
    await deband.async_turn_on()
    coord.client.patch_section.assert_awaited_with("video", {"deband_enabled": True})

    wl_desc = next(n for n in NUMBERS if n.key == "display_white_level")
    wl = VoidVideoNumber(coord, wl_desc)
    assert wl.native_value == 120.0
    await wl.async_set_native_value(150.0)
    coord.client.patch_section.assert_awaited_with("display", {"white_level": 150.0})

    # Power buttons respect permissions
    buttons = {d.key: VoidVideoButton(coord, d) for d in BUTTONS}
    assert buttons["restart_host"].available is True
    assert buttons["shutdown_host"].available is False
    await buttons["toggle_menu"].async_press()
    coord.client.post_command.assert_awaited_with("menu", "toggle")

    # Remote supports OSD navigation and slot hotkeys
    remote = VoidVideoRemote(coord)
    await remote.async_send_command(["menu_down", "slot_3"])
    coord.client.post_command.assert_awaited_with("menu", "down")


@pytest.mark.asyncio
async def test_coordinator_fires_realtime_automation_events() -> None:
    coord, bus = _make_coordinator()

    await coord._handle_event(
        {
            "type": "state.updated",
            "topic": TOPIC_SIGNAL_ASPECT_RATIO,
            "data": {
                **coord.data[TOPIC_SIGNAL_ASPECT_RATIO],
                "snap_aspect_ratio": 1.85,
            },
        }
    )
    assert bus.events[-1][0] == EVENT_VOIDVIDEO
    assert bus.events[-1][1]["kind"] == "aspect_ratio_changed"
    assert bus.events[-1][1]["aspect_ratio"] == 1.85
    assert bus.events[-1][1]["previous_aspect_ratio"] == 2.39

    await coord._handle_event(
        {
            "type": "state.updated",
            "topic": TOPIC_SIGNAL_CONTENT,
            "data": {**coord.data[TOPIC_SIGNAL_CONTENT], "eotf_type": "sdr"},
        }
    )
    assert bus.events[-1][1]["kind"] == "signal_format_changed"
    assert bus.events[-1][1]["format"] == "SDR"
    assert bus.events[-1][1]["previous_format"] == "HDR10 (PQ)"
    assert bus.events[-1][1]["hdr"] is False

    # contracts.changed triggers background contract refresh
    scheduled: list[Any] = []
    coord.hass.async_create_task = lambda coro: (scheduled.append(coro), coro.close())
    await coord._handle_event({"type": "contracts.changed", "contract_hash": "abc123"})
    assert len(scheduled) == 1


@pytest.mark.asyncio
async def test_beta_processor_compatibility_without_develop_topics() -> None:
    coord, _ = _make_coordinator()
    # Simulate a beta processor: no state/setting_slots, no config/black_bars,
    # and stereo_input living under config/video instead of config/stereo.
    coord.data.pop(TOPIC_SETTING_SLOTS, None)
    coord.data[TOPIC_CONFIG_VIDEO]["stereo_input"] = "auto"
    coord.data[TOPIC_SYSTEM] = {"version": "20263B12", "build_date": "2026-12-01"}
    coord.data[TOPIC_UPDATE] = {"channel": "beta", "update_pending": False}
    coord.owner_contracts["config_schemas"].append(
        {
            "topic": TOPIC_CONFIG_VIDEO,
            "field_metadata": {
                "stereo_input": {
                    "offered_choices": [
                        {"value": "auto", "label": "Automatic"},
                        {"value": "side_by_side", "label": "Side-by-Side"},
                    ]
                }
            },
        }
    )

    slot_sel = VoidVideoSettingSlotSelect(coord)
    assert slot_sel.available is False

    bb_spec = next(s for s in CONFIG_SELECTS if s.key == "black_bar_detection_mode")
    assert VoidVideoConfigSelect(coord, bb_spec).available is False

    stereo_spec = next(s for s in CONFIG_SELECTS if s.key == "stereo_input")
    stereo_sel = VoidVideoConfigSelect(coord, stereo_spec)
    assert stereo_sel.available is True
    assert stereo_sel.current_option == "Automatic"
    await stereo_sel.async_select_option("Side-by-Side")
    coord.client.patch_section.assert_awaited_with("video", {"stereo_input": "side_by_side"})

    sensors = {d.key: VoidVideoSensor(coord, d) for d in SENSORS}
    assert sensors["update_channel"].native_value == "beta"
    assert sensors["software_version"].extra_state_attributes["channel"] == "beta"


@pytest.mark.asyncio
async def test_dynamic_choices_topic_schemas_transfers_updates_and_ar_clear() -> None:
    import inspect

    coord, bus = _make_coordinator()

    # Dynamic choices (frame_mixer) and topic_schemas (tone_mapper) decode decoded_value
    fm_spec = next(s for s in CONFIG_SELECTS if s.key == "frame_mixer")
    fm = VoidVideoConfigSelect(coord, fm_spec)
    assert fm.available is True
    assert fm.options == ["None", "Oversample"]
    assert fm.current_option == "Oversample"
    await fm.async_select_option("None")
    coord.client.patch_section.assert_awaited_with("video", {"frame_mixer": "none"})

    tm = VoidVideoPluginSlotSelect(
        coord,
        key="tone_mapper",
        name="Tone mapper",
        icon="mdi:hdr",
        slot_id="tone_mapping",
        topic=TOPIC_CONFIG_TONE_MAPPING_SLOT,
    )
    assert tm.available is True
    assert tm.options == ["Clip", "Void Bright"]
    assert tm.current_option == "Void Bright"

    # Transfer labels map libplacebo enum ints to readable strings
    sensors = {d.key: VoidVideoSensor(coord, d) for d in SENSORS}
    assert sensors["source_transfer"].native_value == "BT.1886"
    assert sensors["target_transfer"].native_value == "Gamma 2.2"

    # update_available handles integer available_updates counts (0 vs 2)
    bs = {d.key: VoidVideoBinarySensor(coord, d) for d in BINARY_SENSORS}
    assert bs["update_available"].is_on is False
    coord.data[TOPIC_UPDATE]["available_updates"] = 2
    assert bs["update_available"].is_on is True

    # aspect_ratio_changed fires on signal loss / snap_value_valid=False so masking resets
    await coord._handle_event(
        {
            "type": "state.updated",
            "topic": TOPIC_SIGNAL_ASPECT_RATIO,
            "data": {
                **coord.data[TOPIC_SIGNAL_ASPECT_RATIO],
                "snap_value_valid": False,
                "snap_aspect_ratio": 0.0,
                "locked": False,
            },
        }
    )
    assert bus.events[-1][0] == EVENT_VOIDVIDEO
    assert bus.events[-1][1]["kind"] == "aspect_ratio_changed"
    assert bus.events[-1][1]["valid"] is False
    assert bus.events[-1][1]["aspect_ratio"] is None
    assert bus.events[-1][1]["previous_aspect_ratio"] == 2.39

    # All registered HA services must be real coroutine functions (never lambdas)
    registered: dict[str, Any] = {}

    class _FakeServices:
        def has_service(self, domain: str, name: str) -> bool:
            return (domain, name) in registered

        def async_register(self, domain: str, name: str, handler: Any, schema: Any = None) -> None:
            registered[(domain, name)] = handler

    fake_hass = types.SimpleNamespace(services=_FakeServices(), data={"voidvideo": {"e1": coord}})
    await async_register_services(fake_hass)
    for name in ALL_SERVICES:
        handler = registered[("voidvideo", name)]
        assert inspect.iscoroutinefunction(handler), f"service {name} must be async def"


@pytest.mark.asyncio
async def test_public_sdk_endpoints_connection_listeners_and_dynamic_slots() -> None:
    from voidvideo_client.generated.models import DisplayMode

    from custom_components.voidvideo.services import SLOT_SCHEMA

    coord, _ = _make_coordinator()

    # Connection-only entities (stateless buttons and remote) are NOT notified on topic updates,
    # only on connect/disconnect (_notify_all / _mark_disconnected).
    toggle_menu_desc = next(b for b in BUTTONS if b.key == "toggle_menu")
    toggle_btn = VoidVideoButton(coord, toggle_menu_desc)
    remote = VoidVideoRemote(coord)

    btn_writes = 0
    remote_writes = 0

    def _btn_write() -> None:
        nonlocal btn_writes
        btn_writes += 1

    def _remote_write() -> None:
        nonlocal remote_writes
        remote_writes += 1

    toggle_btn.async_write_ha_state = _btn_write  # type: ignore[method-assign]
    remote.async_write_ha_state = _remote_write  # type: ignore[method-assign]
    await toggle_btn.async_added_to_hass()
    await remote.async_added_to_hass()

    await coord._handle_event(
        {
            "type": "state.updated",
            "topic": TOPIC_DIAG_STATS,
            "data": {"render_fps": 60.0, "dropped_frames": 2, "latency_ms": 12.0},
        }
    )
    assert btn_writes == 0
    assert remote_writes == 0

    coord._mark_disconnected()
    assert btn_writes == 1
    assert remote_writes == 1
    coord.connected = True

    # Public client.default.* SDK methods are called instead of private _request_json
    buttons = {d.key: VoidVideoButton(coord, d) for d in BUTTONS}
    await buttons["reevaluate_display_mode"].async_press()
    coord.client.default.reevaluate_display_mode.assert_awaited_once()

    await buttons["reset_display_gamma"].async_press()
    coord.client.default.reset_display_gamma_ramp.assert_awaited_once()

    await buttons["reload_plugins"].async_press()
    coord.client.default.reload_plugins.assert_awaited_once()

    await coord.async_set_display_mode(3840, 2160, 23.976)
    coord.client.default.set_display_mode.assert_awaited_once_with(
        body=DisplayMode(width=3840, height=2160, refresh_rate=23.976)
    )

    # Dynamic Setting Slots >= 10 appear in select options, remote hotkeys, and SLOT_SCHEMA
    coord.data[TOPIC_SETTING_SLOTS] = {
        "active_slot": 12,
        "populated": [0, 1, 12],
        "slots": [
            {"slot": 0, "name": ""},
            {"slot": 1, "name": "HDR Movies"},
            {"slot": 12, "name": "Anamorphic"},
        ],
    }
    slot_sel = VoidVideoSettingSlotSelect(coord)
    assert "Slot 12 · Anamorphic" in slot_sel.options
    assert slot_sel.current_option == "Slot 12 · Anamorphic"
    await slot_sel.async_select_option("Slot 12 · Anamorphic")
    coord.client.request_action.assert_awaited()

    assert SLOT_SCHEMA(12) == 12
    await remote.async_send_command(["slot_12"])
