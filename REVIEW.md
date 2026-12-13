# HALO repo review (2026-12-14)

Scope: everything in the repo, with depth on the ESPHome V1 build you run
(`Halo-v1-Mine.yaml` → `feature/display-refresh-button`). Line numbers refer
to the branch at `5e68d9d` (before the fixes).

## Status after fork 1.2.0 (`cd66f32`, `bd8ff98`)

Compiled with ESPHome 2026.11.3 (both `Halo-v1.yaml` locally and
`Halo-v1-Mine.yaml` from GitHub). **Not flashed or tested on the device.**

| Item | Status |
|---|---|
| P1.1 night mode / AQI ring in device config | Fixed (`Halo-v1-Mine.yaml`) |
| P1.2 connect handler, ring off on connect | Fixed |
| P1.3 upstream firmware offered as update | Fixed (ota_channel left out, warning added) |
| P1.4 ESPHome version pins | Fixed (2026.11.0 min, CI 2026.11.3) |
| P1.5 qspi_dbi hard-coded branch in Core | Fixed |
| P1.6 history flush data loss / zeros / device name / no clock | Fixed |
| P1.7 importer partial-hour overwrite | Fixed |
| P2.1 humidity under-read | Fixed (Magnus re-reference) |
| P2.2 offsets | Ranges narrowed; default kept at 6 °C (your unit needs ~8) |
| P2.3 AQI unit, rounding, averaging, duplication, EVAC, colours | Fixed |
| P2.3 "NowCast AQI" | Confirmed not NowCast; documented, name kept for history |
| P2.4 MiCS colours | Fixed, rebased on the driver's baseline ratio (see corrected text) |
| P2.5 RH band, VOC comment/placeholder | Fixed. CO2 420 ppm target left |
| P2.6 LED driver timing, gamma | Left as is (works on your unit) |
| Defaults table | Celsius, AP password, web auth, BLE scan window, page rotation, reinit interval, logger: done. Night mode / AQI ring defaults unchanged |
| P3 tidy-up | Done, except the `qspi_dbi` to `mipi_spi` port (still needed before ESPHome 2027.5) |
| P3 docs/CI/hygiene | Done, except empty READMEs and E-Paper |
| API encryption (new) | Your device config has no `api: encryption:` key; not added because HA would need re-pairing |

Priority key: **P1** affects your device now or risks data/firmware loss.
**P2** wrong numbers or misleading display. **P3** tidy-up and docs.

---

## P1: fix first

### 1. Night mode and the AQI ring are not in your device config
`Halo-v1-Mine.yaml` lists packages one by one and does not include
`night_mode.yaml` or `air_ring.yaml`, so last session's port does nothing on
your device. Add to its `files:` list:
```yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/night_mode/night_mode.yaml
      - TFT_LCD/T-Display-Long/V1/Firmware/ESPHome/packages/features/air_ring/air_ring.yaml
```
Do item 2 first, or the AQI ring will usually end up off after boot.

### 2. `api.on_client_connected` runs for every API client, not just HA
`Halo-v1-Core.yaml:253-268`. Any API connection runs it, including the
ESPHome dashboard's log viewer. Each time it:
- turns the LED ring off and resets its colour to white;
- flushes the offline AQI buffer to whichever client connected, then clears
  it. If the dashboard connected while HA was down, the buffered history is
  sent to the dashboard and lost.

It also races the AQI ring package. Once HA connects, `air_ring` can switch
the ring on with the AQI colour before this handler's 1 s delay ends. The
handler then turns it off, and `air_ring` never switches it on again. Every
HA restart turns the ring off for the same reason.

Suggested fix:
- only act when the client is Home Assistant (`client_info` contains
  "Home Assistant");
- seed white and set `cycleCounter = 31` only on the first connect;
- don't turn the ring off on reconnects.

### 3. The "HALO Firmware" update entity offers upstream's stock firmware
`packages/features/ota/ota_channel.yaml` points at
`yashmulgaonkar.github.io/halo/firmware/manifest.json`. Today that serves
upstream's "HALO ESPHome firmware (old UI)" `26.7.25.2`. Your device reports
`1.1.0 (base 26.7.25.2)`, which doesn't match, so HA will likely show an
update. Installing it would replace your fork with stock firmware. The Beta
URL returns 404. Upstream recently had to disable Wi-Fi updates on V2 for the
same reason (commit `679ab86`).

Recommendation: remove `ota_channel.yaml` from `Halo-v1-Mine.yaml` (you
update through the ESPHome dashboard anyway). If you want it later, publish
your own manifest from your fork's CI.

### 4. Minimum ESPHome and CI versions are too old for the code
The code now needs ESPHome **2026.11+** (the LED driver's accessor API and
`ProgmemStringRef`). Still pinned old:
- `min_version: 2026.7.2` in `Halo-v1.yaml`, `Halo-v1-dev.yaml`,
  `Halo-v1-Mine.yaml`;
- `pip install "esphome==2026.7.2"` in `.github/workflows/tft_lcd_ota-update.yml:61`.

As things stand, CI fails on push and older ESPHome installs fail with
confusing compile errors. Bump all of them to `2026.11.0`.

### 5. Core hard-codes your feature branch for `qspi_dbi`
`Halo-v1-Core.yaml:36-39` pulls `qspi_dbi` from
`github://wander00-1/halo@feature/display-refresh-button` with
`refresh: always`. Problems:
- once the branch is merged and deleted, every build breaks;
- local or USB builds ignore your local `components/qspi_dbi` edits;
- every build downloads from GitHub again.

Move this out of Core. Use the local `path:` in `Halo-v1.yaml`/`-dev.yaml`
(like `ws2812_bitbang`), and point the GitHub source at `@main` in
`Halo-v1-Mine.yaml`. `Mine` also lists `ws2812_bitbang` in two sources; one
entry with both components is enough.

### 6. AQI history: flush can lose data and writes zeros
`packages/features/airq/airq_history.yaml:94-177`
- **Buffer cleared even if sending failed.** `send_homeassistant_action`
  has no result to check, and the loop sends every batch in one main-loop
  pass. 3 days at 60 s is 4,320 rows, or 22 events of about 33 KB each. That
  can overrun the API send buffer, and dropped batches are still cleared.
  Pace the batches (one per loop or every few hundred ms, as asucrews does)
  and stop on disconnect without clearing what wasn't sent.
- **Missing readings become 0.** NaN is replaced by `0.0`, which then lands
  in HA statistics as real zeros and drags the min and mean down. Leave the
  key out of the JSON instead; the AppDaemon app already skips missing keys.
- **Every device reports as `halo`.** `"device"` uses `${name}`, which is
  `halo` on every unit, so the AppDaemon `device_filter` can't tell two
  HALOs apart. Use `App.get_name()`.
- **No samples if HA was never reachable since boot.** Time comes only
  from HA. Adding `sntp` as a second time source would fix this.

### 7. AppDaemon importer overwrites hours with partial data
`HomeAssistant/AppDaemon/apps/halo_sensor_history.py:81-112`
- It builds hourly buckets per event. An hour split across two batches gets
  imported twice, and the second import, with only part of the hour's
  samples, overwrites the first. Collect all batches of a flush (same
  `total`) before importing, or merge with the existing stats.
- The hour HA reconnects in already has real recorder data. Importing the
  offline-only mean for that hour overwrites it. Skip hours at or after the
  first reconnect timestamp.
- Unit mismatch: AQI is imported with unit `None`, but the entity's unit is
  `AQI` (see P2.3). HA flags unit changes in statistics as a repair issue.
- These are long-term statistics only. Imported data shows in statistics
  graphs, not in the History panel. That's expected, but worth knowing.

---

## P2: math and assumptions

### Verified correct
| Item | Check | Result |
|---|---|---|
| PM2.5 → AQI bands | EPA 2024 table, all six bands incl. new top band 225.5-325.4 → 301-500 | Correct (after `feb591a`) |
| °C → °F, K | `x*9/5+32`, `x+273.15` | Correct |
| Temp colour thresholds | Compared in °C before conversion | Correct |
| CO2 colours | 600 / 1000 / 1500 ppm | Reasonable |
| VOC colours / text | 150 / 250 / 400 index | Matches Sensirion guidance |
| SCD4x pressure comp | BME280 pressure in hPa | Correct unit |
| LED bit timing @240 MHz | T0H 96 cyc = 0.40 µs, T1H 192 cyc = 0.80 µs, bit 300 cyc = 1.25 µs | Matches WS2812 (see note) |
| LED frame | 11 × 24 bits × 1.25 µs = 330 µs | Matches comment |
| History sizing | 3 d × 86400 / 60 s = 4,320 rows, 263 KB PSRAM; cap 20,160 rows = 1.27 MB | Correct, fits `uint16_t` |
| History JSON entry | Worst case 190 chars vs 240-byte buffer | Fits |
| Ring buffer start index | Oldest = 0 until full, then `head` | Correct |

### 1. Humidity is under-read because only temperature is offset
`Halo-v1-Core.yaml:1037-1038, 1099-1100`. Subtracting a fixed temperature
offset leaves relative humidity referenced to the hotter sensor, so RH reads
low. Using the Magnus formula at a true 22 °C:

| Temp offset | Sensor shows | Real RH |
|---|---|---|
| 2.3 °C | 40 % | 46 % |
| 2.3 °C | 50 % | 57.5 % |
| 6.0 °C (current default) | 40 % | 57 % |
| 6.0 °C (current default) | 50 % | 71.5 % |

A fixed RH offset can't correct this because the error scales with RH. Fix
either way:
- use the sen5x `temperature_compensation: offset:` option, which corrects
  RH inside the sensor; or
- recompute RH from vapour pressure, as asucrews does (commit `4f9feea`).

Your RH display and its comfort colours are probably reading 6 to 20 points
low right now.

### 2. Temperature offset
Correction after reading your device: you run an 8.0 °C offset, raw SEN55
is ~32 °C and the BME280 reads 33.2 °C, so your board self-heats far more
than the ~2.3 °C asucrews measured. Neither number is a safe default; check
against a reference thermometer after 30+ minutes running. The ±70 °C
range on the offset number is also far wider than useful; ±10 is plenty.
BME280 temperature and humidity go to HA with no correction, so HA shows two
disagreeing room temperatures.

### 3. AQI details
- **Unit:** the "Computed AQI" sensor has `unit_of_measurement: "AQI"` with
  `device_class: aqi`. HA expects no unit for that device class and logs a
  warning. Remove the unit.
- **Rounding:** EPA truncates PM2.5 to 0.1 µg/m³ and rounds the AQI to the
  nearest integer. The code casts with `(int)`, which can read 1 low.
- **Averaging:** AQI is defined on 24-hour (or NowCast) averages. The tile
  uses each 10 s reading, so it jumps around. A 10 to 15 minute moving
  average would match what people expect from an "AQI".
- **Duplicated math:** the same band table appears twice (label and colour
  lambdas). Compute once into `computed_halo_aqi` and drive both from it.
- **"EVAC" above 500.4 µg/m³:** alarmist for a non-certified sensor; "500+"
  is clearer. 325.5 to 500.4 shows a flat 500.
- **"NowCast AQI" sensor:** confirmed from the ESPHome 2026.11 source: it
  is the AQI of the current PM2.5 and PM10 readings (higher of the two),
  not a NowCast. Its PM2.5 top band also runs to 500.4 µg/m³ where the EPA
  2024 table stops at 325.4, so the two sensors differ above 225 µg/m³.
- **Colours:** close to EPA but not exact. EPA uses `00E400`, `FFFF00`,
  `FF7E00`, `FF0000`, `8F3F97`, `7E0023`.

### 4. MiCS-4514 colour thresholds don't match what the driver reports
Correction: the first version of this section said methane would be
"almost always red". Your device read CH4, H2, ethanol and NH3 = 0 and
CO = 4.1, and the ESPHome driver source explains why. It stores the
sensor's resistance at the first reading after boot and reports every gas
as a fixed curve of one ratio `r` against that baseline (CO 4.2/r^1.2,
H2 0.85/r^1.75, ethanol 1.52/r^1.55, NH3 0.9/r^4.6, CH4 630/r^4.4, each
zeroed outside a range). So:
- the values are relative to the air at boot, not absolute ppm;
- in unchanged air CO reads 4.2, the others 0, and CH4 jumps straight from
  0 to ~1000 once r drops below 0.9;
- ethanol reads 1.52 right at r = 1.0, which the old bands coloured orange;
- ppm limits (EPA CO 9/35, datasheet ranges) don't apply to these numbers.

Fixed in 1.2.0: colours now mark how far r has moved (green above 0.9,
yellow above 0.7, orange above 0.5, red below), with each threshold being
that gas's curve evaluated at those ratios. NO2 keeps its bands, which sit
at about ratio 1.2 / 1.4 / 1.6 above your offset-adjusted baseline.

### 5. Smaller sensor notes
- **CO2 calibration button** targets 420 ppm. Outdoor CO2 in 2026 is about
  425-430 ppm; a ~1 % difference.
- **VOC learning times** are 72 h (offset and gain) versus Sensirion's 12 h
  default. That's slower to adapt; fine if deliberate, but the comment
  implies these are the guideline values.
- **RH comfort band:** green only from 30 to 50 %. EPA and ASHRAE use 30-60 %,
  so 50-60 % shows yellow.
- **VOC placeholder:** text is `"000.0"` but the format is `%3d`.

### 6. LED driver notes (`components/ws2812_bitbang`)
- **SK6812 timing:** the ring is SK68XX (SK6812 family). Its datasheet T1H
  is 0.6 ± 0.15 µs; this driver uses 0.80 µs (Adafruit's WS2812 timing).
  It works on your unit, but if a different batch shows wrong colours,
  try T1H ≈ 0.6 µs.
- **Reset gap:** 60 µs versus SK6812's 80 µs minimum. It doesn't matter in
  practice because `max_refresh_rate: 16ms` spaces frames far apart.
- **Cost:** each frame masks interrupts on both cores for ~0.4 ms. At up to
  62 fps during effects that's ~2.5 % CPU and 0.4 ms Wi-Fi interrupt
  latency. Acceptable, but don't lower `max_refresh_rate`.
- **Gamma:** `gamma_correct: 1.0` (linear) makes low brightness steps
  coarse and colours look washed out. 2.2-2.8 looks more natural; the AQI
  ring colours were picked for linear, so re-check them if you change it.

---

## P2: defaults worth changing for your fork

| Setting | Now | Suggest | Why |
|---|---|---|---|
| Display Temperature Unit | Fahrenheit | Celsius | You're in Australia |
| 24h Clock Format | Off | Your call | |
| SEN55 Temperature Offset | 6.0 °C | Measure (likely ~2-3 °C) | See P2.2 |
| Wi-Fi fallback AP | Open, no password | Add `ap: password:` | Anyone nearby can re-point the device when Wi-Fi drops |
| `web_server` | Port 80, no auth | Add `auth:` or remove | Exposes controls, including factory reset, to the LAN |
| Bluetooth proxy | Active, 1100/1100 ms (100 % duty) | Keep only if you use it | `Halo-v1.yaml` picks the BLE stub because BLE contends with the LED ring, but Core enables a full-duty proxy anyway |
| Night mode | On, sunset→sunrise, 15 % / 10 % | Fine | Check the levels once active |
| Air quality ring | On | Fine after P1.2 | |
| Auto page rotation | Off; a no-op that redraws the screen | Wire up to the 2 pages, or delete | "Page Order" numbers do nothing; `last_touch_time` lives in this package but Core depends on it |
| 30 min preventive display reinit | Always on | Make it a number (0 = off) | Kicks you off the info page every 30 min; revisit if the blanking root cause is gone |
| Logger `component: ERROR` | Hides component warnings | `WARN` | Hides "took too long" warnings that help explain freezes |

---

## P3: code tidy-up

- **Clock redraws every second** (`time_update`, Core:197-199). Update only
  on minute change. Also check `now.is_valid()`: before HA sync it shows
  "12:00AM".
- **Colour if-chains:** each sensor's `on_value` uses 3-4 nested `if`s to
  set a colour. One `text_color: !lambda` per label would cut ~300 lines.
- **Obsolete sdkconfig in `packages/system/esphome_core.yaml`:**
  - `CONFIG_LWIP_TCPIP_RECVMBOX_SIZE: "256"` is above the ESP-IDF maximum
    of 64 and is ignored;
  - `enable_idf_experimental_features` isn't needed at 80 MHz PSRAM;
  - `CONFIG_ESP32_WIFI_*` are legacy names (`CONFIG_ESP_WIFI_*`);
  - 64 KB TCP send and receive windows per socket is generous.
- **`platformio_options: board_build.*`** in `Halo-v1.yaml`, `-dev`, `-Mine`
  is ignored by the esp-idf toolchain. `-Mine` says `qio`, `-dev` says
  `dio`, and upstream had to force DIO for its factory image.
- **Logo** is downloaded from `yashmulgaonkar.github.io` at build time.
  Vendor it into `images/` so builds don't depend on that site.
- **`entity_category` casing:** `"Config"`, `"CONFIG"`, `"config"` are all
  used. They work, but pick one.
- **`wifi.on_connect: delay 5s`** has no following action, so it does
  nothing.
- **`qspi_dbi` is deprecated** in favour of `mipi_spi` (warning on 2026.11).
  Your `reinit()` override exists only in `qspi_dbi`, so porting needs
  thought. Not urgent.
- **`qspi_dbi::reinit()`** doesn't pause LVGL flushes during its 240 ms
  reset window. Harmless now; the 250 ms wait in the script covers it.

---

## P3: docs, CI, repo hygiene

- **CI release** (`tft_lcd_ota-update.yml:37`) tags releases with the
  upstream `version` substitution (`26.7.25.2`), not `fork_version`. It also
  publishes GitHub Pages for your fork, which no device reads. Switch it to
  `fork_version`, or drop the release and pages jobs.
- **PACKAGES.md:** shows upstream URLs, lacks the new packages and
  `qspi_dbi`. Rewrite it around your fork's `Halo-v1-Mine.yaml` pattern.
- **CALIBRATION.md:** refers to branch `feat/community-adoption`; update for
  the temperature/RH approach you pick in P2.1.
- **Empty READMEs:** `TFT_LCD/README.md` and `No_Screen/README.md`.
- **`Halo-v1-Mine.yaml` is untracked and not ignored.** It has your device
  name and IP (secrets are `!secret`, so no passwords). Either add it to
  `TFT_LCD/.../ESPHome/.gitignore` or commit it on purpose as your
  reference config.
- **E-Paper build is stale:** Arduino `platform_version: 6.9.0`,
  `min_version: 2025.2.0`. Ignore it unless you build the EPD variant; its CI
  will also fail on 2026.11 changes.

---

## Upstream direction

Upstream now calls the ESPHome build "old UI". Its active work is the
PlatformIO LVGL firmware (`TFT_LCD_LVGL/`) and the V2 board; the ESPHome
files haven't changed since July 2026. In practice your fork is now the
maintained ESPHome build. Plan to carry fixes yourself (or with asucrews,
who is doing the same) rather than waiting on upstream.

## Not verified

- Nothing has been flashed; behaviour on the device is untested.
- The AppDaemon importer changes were syntax-checked only, not run.
- The 10/30/50 % MiCS colour steps are a judgement call, not a standard.
- The real room temperature and RH on your unit (needs a reference
  thermometer/hygrometer).
