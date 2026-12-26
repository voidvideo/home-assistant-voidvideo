"""Tests for MessagePack builders, aspect formatting, and owner actions."""

from __future__ import annotations

import importlib.util
from pathlib import Path

PROTOCOL_PATH = Path(__file__).resolve().parents[1] / "custom_components/voidvideo/protocol.py"
_SPEC = importlib.util.spec_from_file_location("voidvideo_protocol", PROTOCOL_PATH)
assert _SPEC is not None and _SPEC.loader is not None
protocol = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(protocol)


def test_encode_msgpack_primitives_and_utf8_strings() -> None:
    assert protocol.encode_msgpack(None) == [0xC0]
    assert protocol.encode_msgpack(False) == [0xC2]
    assert protocol.encode_msgpack(True) == [0xC3]
    assert protocol.encode_msgpack(0) == [0x00]
    assert protocol.encode_msgpack(9) == [0x09]
    assert protocol.encode_msgpack("ok") == [0xA2, ord("o"), ord("k")]
    # >31 bytes uses str8 (0xd9)
    long_name = "A" * 32
    encoded = protocol.encode_msgpack(long_name)
    assert encoded[:2] == [0xD9, 32]
    assert len(encoded) == 34


def test_setting_slot_action_shape() -> None:
    action = protocol.setting_slot_action("rename", 3, "HDR Movies")
    assert action["kind"] == "request"
    assert action["request_topic"] == "service/setting-slots/mutate"
    assert action["action"] == "request"
    assert action["arguments"][0] == 0x83


def test_plugin_slot_action_shape() -> None:
    action = protocol.plugin_slot_action("tone_mapping", "net.voidvideo.tonemap")
    assert action["kind"] == "request"
    assert action["request_topic"] == "service/plugins/activation"
    assert action["arguments"][0] == 0x82


def test_power_and_core_command_actions() -> None:
    power = protocol.power_action("restart")
    assert power["request_topic"] == "service/system/power"
    assert power["arguments"][0] == 0x81

    cmd = protocol.core_command_action("cmd/blackbar/benchmark")
    assert cmd == {
        "kind": "publish",
        "owner": {"kind": "core"},
        "topic": "cmd/blackbar/benchmark",
        "payload": [0xC0],
    }


def test_format_aspect_ratio_label() -> None:
    assert protocol.format_aspect_ratio_label(None) is None
    assert protocol.format_aspect_ratio_label(0.0) is None
    assert protocol.format_aspect_ratio_label(1.333) == "1.33 (4:3)"
    assert protocol.format_aspect_ratio_label(1.78) == "1.78 (16:9)"
    assert protocol.format_aspect_ratio_label(1.85) == "1.85 (Flat)"
    assert protocol.format_aspect_ratio_label(2.39) == "2.39 (Scope)"
    assert protocol.format_aspect_ratio_label(2.76) == "2.76"


def test_owner_actions_validate_against_voidvideo_client_contracts() -> None:
    try:
        from voidvideo_client.validation import Contracts
    except ImportError:
        return
    contracts = Contracts()
    schema = {"$ref": "#/components/schemas/OwnerAction"}
    for action in (
        protocol.setting_slot_action("select", 1),
        protocol.setting_slot_action("rename", 1, "HDR Movies"),
        protocol.plugin_slot_action("tone_mapping", "net.voidvideo.tonemap.balanced"),
        protocol.power_action("restart"),
        protocol.core_command_action("cmd/blackbar/benchmark"),
    ):
        contracts.validate(schema, action)
