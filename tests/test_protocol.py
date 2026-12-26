"""Tests for JSON owner-action builders and aspect formatting."""

from __future__ import annotations

import importlib.util
from pathlib import Path

PROTOCOL_PATH = Path(__file__).resolve().parents[1] / "custom_components/voidvideo/protocol.py"
_SPEC = importlib.util.spec_from_file_location("voidvideo_protocol", PROTOCOL_PATH)
assert _SPEC is not None and _SPEC.loader is not None
protocol = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(protocol)


def test_no_messagepack_encoder_exists_in_protocol() -> None:
    assert not hasattr(protocol, "encode_msgpack")
    source = PROTOCOL_PATH.read_text()
    assert "msgpack" not in source.lower()
    assert "messagepack" not in source.lower()


def test_setting_slot_action_shape() -> None:
    action = protocol.setting_slot_action("rename", 3, "HDR Movies")
    assert action == {
        "kind": "request",
        "request_topic": "service/setting-slots/mutate",
        "action": "request",
        "arguments": {"operation": "rename", "slot": 3, "name": "HDR Movies"},
    }


def test_plugin_slot_action_shape() -> None:
    action = protocol.plugin_slot_action("tone_mapping", "net.voidvideo.tonemap")
    assert action == {
        "kind": "request",
        "request_topic": "service/plugins/activation",
        "action": "request",
        "arguments": {
            "form": "slot",
            "value": {"slot_id": "tone_mapping", "selected": "net.voidvideo.tonemap"},
        },
    }


def test_power_and_core_command_actions() -> None:
    power = protocol.power_action("restart")
    assert power == {
        "kind": "request",
        "request_topic": "service/system/power",
        "action": "request",
        "arguments": {"action": "restart"},
    }

    cmd = protocol.core_command_action("cmd/blackbar/benchmark")
    assert cmd == {
        "kind": "publish",
        "owner": {"kind": "core"},
        "topic": "cmd/blackbar/benchmark",
        "payload": None,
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
