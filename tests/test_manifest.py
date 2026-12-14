"""Manifest, HACS, translations, and service schema integrity tests."""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPONENT = ROOT / "custom_components/voidvideo"


def test_manifest_and_hacs_are_valid() -> None:
    manifest = json.loads((COMPONENT / "manifest.json").read_text(encoding="utf-8"))
    hacs = json.loads((ROOT / "hacs.json").read_text(encoding="utf-8"))

    assert manifest["domain"] == "voidvideo"
    assert manifest["config_flow"] is True
    assert manifest["iot_class"] == "local_push"
    assert manifest["codeowners"] == ["@voidvideo"]
    assert any(req.startswith("voidvideo-client") for req in manifest["requirements"])
    assert hacs["name"] == "VoidVideo"


def test_strings_and_english_translations_match() -> None:
    strings = json.loads((COMPONENT / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((COMPONENT / "translations/en.json").read_text(encoding="utf-8"))
    assert strings == en
    assert "user" in strings["config"]["step"]
    assert "reconfigure" in strings["config"]["step"]
    assert "init" in strings["options"]["step"]
