# VoidVideo for Home Assistant

[![HACS Custom](https://img.shields.io/badge/HACS-Custom-41BDF5.svg)](https://hacs.xyz/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)

Real-time **local push** Home Assistant integration for the [VoidVideo](https://voidvideo.com) video processor, built on the official [`voidvideo-client`](https://pypi.org/project/voidvideo-client/) Python SDK.

Connects directly over VoidVideo's WebSocket bus (`/api/v1/ws`) with live contract synchronization (`/openapi.json`, `/asyncapi.json`) so signal, aspect ratio, HDR/LLDV, Setting Slot, and Screen Preset transitions fire instantaneously for home-theater automations — including installed VoidVideo plugins.

## Installation (HACS)

1. Open **HACS** in Home Assistant → **Integrations** → menu (`⋮`) → **Custom repositories**.
2. Add `https://github.com/voidvideo/home-assistant-voidvideo` with category **Integration**.
3. Install **VoidVideo** and restart Home Assistant.
4. VoidVideo processors on the same local network are discovered automatically in **Settings → Devices & Services**, or add manually via **Add Integration → VoidVideo** using your processor's host/IP, port (`9100`), and optional API Bearer token if authentication is enabled.

## Versioning & Processor Channels (`beta` vs `develop`)

This integration syncs live OpenAPI/AsyncAPI contracts directly from your connected processor, so a single release automatically adapts to both VoidVideo **`beta`** (public) and **`develop`** builds:

- **Stable releases (`vX.Y.Z`)**: Default HACS releases. Work against both `beta` and `develop` processors; entities backed by `develop`-only topics (such as Setting Slots or `config/black_bars`) automatically appear as `unavailable` on `beta` and activate on `develop`.
- **Pre-releases (`vX.Y.Z-beta.N`)**: Published as GitHub Pre-releases for features that depend on unreleased `develop` transport/client changes (`voidvideo-client` pre-releases on PyPI). Opt in via HACS's **Show beta versions** toggle.
- Check the diagnostic **Update channel** sensor (`sensor.voidvideo_update_channel`) to see which processor channel (`beta` / `develop` / `stable`) Home Assistant is connected to.

## Real-Time Entities

- **Binary Sensors**: Signal Present, HDR Active, Dolby Vision (LLDV) Active, Aspect Ratio Locked, Display LUT Active, Display HDR Output Active, plus diagnostics (Display HDR Supported, 3D Frame Packing Supported, Frame Mixing Active, Update Available, License Valid).
- **Sensors**: Signal Format (`No Signal`, `SDR`, `HLG`, `HDR10 (PQ)`, `Dolby Vision (LLDV)`), Signal Resolution, Signal Frame Rate, Signal Peak Luminance, Detected Aspect Ratio (with crop pixel attributes), Aspect Ratio Label (`1.78 (16:9)`, `1.85 (Flat)`, `2.39 (Scope)`, …), Active Setting Slot, Active Screen Preset, Active Capture Input, Output Display Mode, Output Refresh Rate, Display LUT Status, Source/Target Transfer, opt-in Scene Peak / Average Luminance (metering), and performance diagnostics (Render FPS, Input FPS, Dropped Frames, Render Latency, GPU, Software Version).
- **Selects**: Setting Slot (`0–9` with custom names), Screen Preset, Capture Input, Tone Mapper, Display LUT Group, Upscaler, Downscaler, Frame Mixer, HDR Tone Mapping Curve, HDR/SDR Output Primaries & Transfer (automatically unavailable when Display LUT owns them), Black Bar Detection Mode, 3D Input/Output Mode, Cinema Zoom Mode.
- **Switches**: Display LUT, Display HDR Output, Capture Low Latency, LLDV Processing, Debanding, Dithering, HDR Peak Detection, Non-Linear Stretch.
- **Numbers**: Display White Level (nits), Display Black Level (nits), HDR Tone Exposure, HDR Contrast Recovery, Non-Linear Stretch Horizontal.
- **Buttons**: Toggle OSD Menu, Toggle Stats Overlay, Reset Statistics, Toggle Fullscreen, Run Black-Bar Benchmark, Re-evaluate Display Mode, Reset Display Gamma, Reload Plugins, Restart Host, Shut Down Host (availability follows `state/system/power` permissions).
- **Remote (`remote.voidvideo`)**: OSD navigation (`menu_toggle`, `menu_up`, `menu_down`, `menu_left`, `menu_right`, `menu_enter`, `menu_back`), overlays (`stats_toggle`, `stats_reset`, `fullscreen_toggle`), `blackbar_benchmark`, and instant Setting Slot switching (`slot_0`..`slot_9`).

## Real-Time Events (`voidvideo_event`)

High-priority state transitions immediately fire `voidvideo_event` on the Home Assistant event bus:

- `kind: aspect_ratio_changed` — `aspect_ratio`, `previous_aspect_ratio`, `measured_aspect_ratio`, `label`, `valid`, `locked`, `frame_width`, `frame_height` (fires with `valid: false` when signal is lost so masking and lighting automations can reset)
- `kind: signal_format_changed` — `format`, `previous_format`, `hdr`, `lldv`, `width`, `height`, `frame_rate`
- `kind: setting_slot_changed` — `slot`, `previous_slot`, `name`
- `kind: screen_preset_changed` — `preset_id`, `previous_preset_id`, `name`
- `kind: toast` — `category`, `message`
- `kind: capture` / `kind: display_operation` / `kind: scene_change` (opt-in in Options Flow)

## Services

- `voidvideo.patch_setting` — patch any core or plugin setting (`section` + `data`)
- `voidvideo.select_setting_slot` / `save_setting_slot` / `rename_setting_slot` / `clear_setting_slot`
- `voidvideo.select_screen_preset`
- `voidvideo.set_display_mode`
- `voidvideo.send_command` / `voidvideo.invoke_action`

## Example Automations

### Horizontal Masking Cover (16:9 Default to 2.4:1 Scope) with Signal-Loss Reset

```yaml
alias: Horizontal Screen Masking
mode: restart
triggers:
  - trigger: event
    event_type: voidvideo_event
    event_data:
      kind: aspect_ratio_changed
actions:
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ not trigger.event.data.valid }}"
        sequence:
          - action: cover.open_cover
            target:
              entity_id: cover.screen_masking
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.locked and (trigger.event.data.aspect_ratio | float(0)) >= 2.25 }}"
        sequence:
          - action: cover.set_cover_position
            target:
              entity_id: cover.screen_masking
            data:
              position: 25
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.locked and (trigger.event.data.aspect_ratio | float(0)) >= 1.82 and (trigger.event.data.aspect_ratio | float(0)) < 2.25 }}"
        sequence:
          - action: cover.set_cover_position
            target:
              entity_id: cover.screen_masking
            data:
              position: 90
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.locked and (trigger.event.data.aspect_ratio | float(0)) < 1.82 }}"
        sequence:
          - action: cover.open_cover
            target:
              entity_id: cover.screen_masking
```

### Turn Off Theater Lights on 2.40 Scope

```yaml
alias: Turn Off Theater Lights on Scope
mode: restart
triggers:
  - trigger: event
    event_type: voidvideo_event
    event_data:
      kind: aspect_ratio_changed
actions:
  - choose:
      - conditions:
          - condition: template
            value_template: "{{ trigger.event.data.valid and trigger.event.data.locked and (trigger.event.data.aspect_ratio | float(0)) >= 2.25 }}"
        sequence:
          - action: light.turn_off
            target:
              entity_id: light.theater_lights
      - conditions:
          - condition: template
            value_template: "{{ (not trigger.event.data.valid) or (trigger.event.data.locked and (trigger.event.data.aspect_ratio | float(0)) < 2.0) }}"
        sequence:
          - action: light.turn_on
            target:
              entity_id: light.theater_lights
```

### Switch Projector Picture Mode on HDR vs SDR

```yaml
alias: Switch Projector Mode on HDR Change
trigger:
  - platform: state
    entity_id: binary_sensor.voidvideo_hdr_active
action:
  - choose:
      - conditions:
          - condition: state
            entity_id: binary_sensor.voidvideo_hdr_active
            state: "on"
        sequence:
          - service: select.select_option
            target:
              entity_id: select.voidvideo_setting_slot
            data:
              option: "Slot 1 · HDR Movies"
```
