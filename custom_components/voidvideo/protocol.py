"""Owner-action payload builders and aspect formatting for VoidVideo `/api/v1/actions`."""

from __future__ import annotations

from typing import Any


def setting_slot_action(operation: str, slot: int, name: str = "") -> dict[str, Any]:
    """Build a `service/setting-slots/mutate` JSON owner action for `/api/v1/actions`."""
    return {
        "kind": "request",
        "request_topic": "service/setting-slots/mutate",
        "action": "request",
        "arguments": {"operation": operation, "slot": int(slot), "name": name},
    }


def plugin_slot_action(slot_id: str, selected: str) -> dict[str, Any]:
    """Build a `service/plugins/activation` JSON slot-selection action for `/api/v1/actions`."""
    return {
        "kind": "request",
        "request_topic": "service/plugins/activation",
        "action": "request",
        "arguments": {"form": "slot", "value": {"slot_id": slot_id, "selected": selected}},
    }


def power_action(action: str) -> dict[str, Any]:
    """Build a `service/system/power` JSON owner action (`restart`, `shutdown`, or `quit`)."""
    return {
        "kind": "request",
        "request_topic": "service/system/power",
        "action": "request",
        "arguments": {"action": action},
    }


def core_command_action(topic: str, payload: Any = None) -> dict[str, Any]:
    """Build a core `publish` JSON command action for `/api/v1/actions`."""
    return {
        "kind": "publish",
        "owner": {"kind": "core"},
        "topic": topic,
        "payload": payload,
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
