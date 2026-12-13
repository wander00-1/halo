# Modular packages (HALO, wander00-1 fork)

Requires **ESPHome 2026.11.0 or later** (the LED driver and the offline
history code use APIs added in 2026.11).

## Home Assistant / ESPHome dashboard config

List the leaf packages once, and load the repo-root `ws2812_bitbang` LED
driver via `external_components` (the display uses ESPHome's built-in
`mipi_spi` driver). Do **not** add `Halo-v1.yaml` to the `files:` list as
well: it already includes Core, and Core twice gives a
"Duplicate switch ... Startup Light Blink" error.

```yaml
esphome:
  name: halo-v1-xxxxxx
  friendly_name: Halo Air Quality Sensor xxxxxx
  name_add_mac_suffix: false
  min_version: 2026.11.0

external_components:
  - source: github://wander00-1/halo@main
    components: [ws2812_bitbang]

wifi:
  ssid: !secret wifi_ssid
  password: !secret wifi_password
  power_save_mode: none
  use_psram: true
  ap:
    ssid: Halo Hotspot
    password: !secret halo_ap_password

web_server:
  auth:
    type: digest
    username: !secret halo_web_username
    password: !secret halo_web_password

ota:
  - platform: esphome
    id: ota_default

packages:
  remote_package:
    url: https://github.com/wander00-1/halo/
    ref: main
    refresh: 1d
    files:
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/base/globals.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/system/esphome_core.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/ble/ble_stub.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/airq/airq_history.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/page_rotation/page_rotation.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/night_mode/night_mode.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/air_ring/air_ring.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/Halo-v1-Core.yaml
```

When testing a branch, use the branch name in both refs and
`refresh: 0s` / `refresh: always` so each build fetches it again.

## Packages

| Package | Required | What it does |
|---|---|---|
| `base/globals.yaml` | yes | Shared globals (`boot_complete`, `ota_in_progress`) |
| `system/esphome_core.yaml` | yes | ESP32-S3, PSRAM, logger, sdkconfig tuning |
| `features/page_rotation/page_rotation.yaml` | yes | Touch-time globals Core needs; optional auto rotation between pages |
| `features/ble/ble_stub.yaml` or `ble_improv.yaml` | one of them | Stub, or Improv Wi-Fi provisioning over BLE |
| `features/airq/airq_history.yaml` | no | Buffers readings in PSRAM while HA is away; sends them on reconnect |
| `features/night_mode/night_mode.yaml` | no | Dims the backlight and ring at night (sun.sun or fixed hours) |
| `features/air_ring/air_ring.yaml` | no | LED ring glows the current AQI colour |
| `features/weather/weather_ha.yaml` | no | HA weather temperature and condition sensors |
| `features/wireguard/wireguard.yaml` | no | WireGuard VPN (needs `wg_*` secrets) |
| `features/ota/ota_channel.yaml` | **no, leave out** | Points at upstream's firmware manifest; HA would offer upstream stock firmware as an "update" and replace this fork |

`Core` must come last in `files:`.

## Local / CI

[`Halo-v1.yaml`](Halo-v1.yaml) and [`Halo-v1-dev.yaml`](Halo-v1-dev.yaml) use
sibling `!include`s from this directory and a local `external_components`
path to the repo-root `components/`. CI builds `Halo-v1.yaml`.

Calibration: [`CALIBRATION.md`](CALIBRATION.md).
