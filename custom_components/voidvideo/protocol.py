"""Minimal MessagePack and owner-action payload builders for VoidVideo `/api/v1/actions`."""

from __future__ import annotations

from typing import Any


def encode_msgpack(value: Any) -> list[int]:
    """Encode a Python value (None, bool, int, str, list, dict) as MessagePack bytes."""
    if value is None:
        return [0xC0]
    if isinstance(value, bool):
        return [0xC3 if value else 0xC2]
    if isinstance(value, int):
        if 0 <= value <= 0x7F:
            return [value]
        if -32 <= value < 0:
            return [value & 0xFF]
        if 0 <= value <= 0xFF:
            return [0xCC, value]
        if 0 <= value <= 0xFFFF:
            return [0xCD, (value >> 8) & 0xFF, value & 0xFF]
        if 0 <= value <= 0xFFFFFFFF:
            return [
                0xCE,
                (value >> 24) & 0xFF,
                (value >> 16) & 0xFF,
                (value >> 8) & 0xFF,
                value & 0xFF,
            ]
        raise ValueError(f"Unsupported integer range for MessagePack: {value}")
    if isinstance(value, str):
        raw = list(value.encode("utf-8"))
        length = len(raw)
        if length <= 31:
            return [0xA0 + length, *raw]
        if length <= 0xFF:
            return [0xD9, length, *raw]
        if length <= 0xFFFF:
            return [0xDA, (length >> 8) & 0xFF, length & 0xFF, *raw]
        raise ValueError("String too long for MessagePack")
    if isinstance(value, (list, tuple)):
        length = len(value)
        if length <= 15:
            header = [0x90 + length]
        elif length <= 0xFFFF:
            header = [0xDC, (length >> 8) & 0xFF, length & 0xFF]
        else:
            raise ValueError("Array too long for MessagePack")
        out = list(header)
        for item in value:
            out.extend(encode_msgpack(item))
        return out
    if isinstance(value, dict):
        length = len(value)
        if length <= 15:
            header = [0x80 + length]
        elif length <= 0xFFFF:
            header = [0xDE, (length >> 8) & 0xFF, length & 0xFF]
        else:
            raise ValueError("Map too long for MessagePack")
        out = list(header)
        for key, item in value.items():
            out.extend(encode_msgpack(key))
            out.extend(encode_msgpack(item))
        return out
    raise TypeError(f"Unsupported MessagePack type: {type(value).__name__}")


def setting_slot_action(operation: str, slot: int, name: str = "") -> dict[str, Any]:
    """Build a `service/setting-slots/mutate` owner action for `/api/v1/actions`."""
    return {
        "kind": "request",
        "request_topic": "service/setting-slots/mutate",
        "action": "request",
        "arguments": encode_msgpack({"operation": operation, "slot": int(slot), "name": name}),
    }


def plugin_slot_action(slot_id: str, selected: str) -> dict[str, Any]:
    """Build a `service/plugins/activation` slot-selection action for `/api/v1/actions`."""
    return {
        "kind": "request",
        "request_topic": "service/plugins/activation",
        "action": "request",
        "arguments": encode_msgpack(
            {"form": "slot", "value": {"slot_id": slot_id, "selected": selected}}
        ),
    }


def power_action(action: str) -> dict[str, Any]:
    """Build a `service/system/power` owner action (`restart`, `shutdown`, or `quit`)."""
    return {
        "kind": "request",
        "request_topic": "service/system/power",
        "action": "request",
        "arguments": encode_msgpack({"action": action}),
    }


def core_command_action(topic: str, payload: Any = None) -> dict[str, Any]:
    """Build a core `publish` command action for `/api/v1/actions`."""
    return {
        "kind": "publish",
        "owner": {"kind": "core"},
        "topic": topic,
        "payload": encode_msgpack(payload),
    }


def format_aspect_ratio_label(ratio: float | None) -> str | None:
    """Map a numeric aspect ratio to a concise home-theater automation label."""
    if ratio is None or ratio <= 0:
        return None
    buckets = (
        (1.333, "1.33 (4:3)"),
        (1.66, "1.66"),
        (1.778, "1.78 (16:9)"),
        (1.85, "1.85 (Flat)"),
        (2.00, "2.00"),
        (2.20, "2.20"),
        (2.39, "2.39 (Scope)"),
    )
    for target, label in buckets:
        if abs(ratio - target) <= 0.04:
            return label
    return f"{ratio:.2f}"
