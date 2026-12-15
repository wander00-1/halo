# TODO

## Check on the device (fork 1.3.0, branch feature/mipi-spi-display)
- Turn "Display Auto Refresh" off and leave it > 24 h: if the screen never blanks, the reinit isn't needed with mipi_spi (leave it off, or remove it later); if it blanks, turn it back on
- Then merge to main, switch `Halo-v1-Mine.yaml` refs back to `@main` (components list stays `[ws2812_bitbang]`)

## Check on the device (fork 1.2.0)
- Startup rainbow runs ~30 s with HA down, or stops as soon as HA connects
- Turning "Halo" off stays off
- Open the ESPHome dashboard log viewer: ring must NOT turn off
- Restart HA: ring must stay as it was
- Night mode dims backlight and ring after sunset, restores in the morning
- Humidity now reads much higher (raw ~45 % → ~70 % with the 8 °C offset): compare with a reference hygrometer
- Temperature vs a reference thermometer; adjust "SEN55 Temperature Offset"
- AQI tile: EPA colours, steadier (10-min mean)
- Gas rows mostly green in clean air
- Clock updates each minute; "--:--" before time sync
- Web UI at http://192.168.55.112 asks for a login
- AQI history: stop HA (or block it) > 2 h, reconnect, check "Buffered Entries" drains to 0 in batches and the AppDaemon log shows imports

## To build
- Maybe from asucrews/halo: weather page with forecast; median of three temperature sensors

## Tidy up
- Remove `refresh: 0s` / `refresh: always` from `Halo-v1-Mine.yaml` once testing is done
- Empty READMEs: `TFT_LCD/README.md`, `No_Screen/README.md`
- E-Paper firmware is stale (Arduino 6.9.0, min 2025.2.0); only matters if you build it

## Done
- 2026-12-15: Night touch wake ("Night Touch Wake", default 3 min) and "Display Auto Refresh" switch added; touch wake verified on device; web_server version 3 restored in local config
- 2026-12-14: API encryption added to `Halo-v1-Mine.yaml` (key in secrets), flashed, encrypted handshake verified
- 2026-12-14: 1.3.0 flashed from this PC (WSL, ~/halo-mine). Verified: screen, colours, info page 1.3.0, refresh button reinit (one harmless SPI "already registered" error, 161 ms)
- 2026-12-14: Display ported from `qspi_dbi` to ESPHome's `mipi_spi` (branch `feature/mipi-spi-display`, fork 1.3.0); reinit re-runs the generated init sequence; compiles clean on 2026.11.3
- 2026-12-14: Merged `feature/display-refresh-button` into `main` (fast-forward); `Halo-v1-Mine.yaml` refs switched to `@main`
- 2026-12-14: 1.2.0 installed from HA. Verified: page rotation, AQI-coloured LED ring, Computed AQI unit-change repair accepted
- 2026-12-14: Fork 1.2.0: all REVIEW.md P1 fixes plus most P2/P3 (cd66f32, bd8ff98); compiled with ESPHome 2026.11.3 locally and from GitHub
- 2026-12-14: Repo review written (REVIEW.md)
- 2026-12-14: Ported from asucrews: startup rainbow fix, EPA 2024 PM2.5 top band, AQI history fill sensors (feb591a); night_mode + air_ring packages (5e68d9d)
- 2026-12-14: Checked upstream lvgl-2026.12.9.1: only touches the PlatformIO LVGL firmware and V2; ESPHome build unchanged since July
- 2026-11-24: ws2812_bitbang ported to ESPHome 2026.11 accessor API (bd44ac6), flashed and LED ring verified
- 2026-11-24: airq_history action strings fixed for ESPHome 2026.11 (a7151cd), build verified

## Notes
- asucrews/halo: Core diverges heavily (mipi_spi display, own touch/device page). Cherry-pick, don't merge.
- truffshuff/halo: 2025, old repo layout, nothing to take.
- Upstream treats the ESPHome build as "old UI"; this fork is effectively its maintainer now.
