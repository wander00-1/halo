# Sensor calibration and heat management (HALO)

HALO shares the same sensor family as many ESPHome air-quality boards
(SCD4x, SEN55, MiCS-4514, BME280). These notes cover the controls exposed
in this firmware (fork version 1.2.0+).

## CO₂ (SCD4x)

- **Forced calibration:** Home Assistant button `Calibrate SCD40 To 420ppm`,
  or API service `calibrate_co2_value` with a target ppm. Take the device
  outdoors (or to known fresh air) for several minutes before calibrating.
- **Automatic self-calibration (ASC):** Switch `CO2 Auto Calibration`.
  The SCD4x forgets ASC across power loss. HALO uses stop → write ASC →
  start periodic measurement so the command is accepted while idle.
- **Pressure compensation:** CO₂ readings use BME280 pressure as
  `ambient_pressure_compensation_source`.

## SEN55 temperature / humidity

- The USB-powered display board self-heats, by several °C (one unit ran
  ~8 °C above the room). **SEN55 Temperature Offset** (default 6.0 °C) is
  subtracted from the raw reading. Tune it until SEN55 tracks a reference
  room thermometer.
- **Humidity follows the temperature offset automatically.** The SEN55
  measures RH at its own, hotter temperature. Firmware re-references it to
  the corrected room temperature (Magnus formula, constant vapour pressure),
  so set the temperature offset first. Getting it right matters: with an
  8 °C offset, a raw 45 % becomes ~71 % in the room.
- **SEN55 Humidity Offset** (default 0) is applied after that correction;
  adjust only if RH is still off versus a reference hygrometer.
- **BME280** temperature and humidity are raw (board-heated) diagnostic
  entities; the corrected room values come from the SEN55.
- Continuous always-on reporting favors responsiveness over thermal
  settling. If you need better absolute T/RH accuracy, increase airflow
  around the vents and re-tune offsets after a 30+ minute warm-up.

## SEN55 model / NOx / fan clean

- Firmware forces `model: sen55` so NOx stays enabled on modules that
  misreport as SEN54 (requires ESPHome **2026.7.2+**).
- Button **Clean SEN55** (and API `sen55_clean`) runs the fan autoclean cycle.
- VOC index thresholds for the **VOC Quality** text sensor follow Sensirion
  guidance (Improved / Normal / Abnormal / …).

## AQI

- **Computed AQI** (display tile, LED ring, HA) is the US EPA PM2.5 AQI with
  the 2024 breakpoints, computed from a 10-minute mean of PM2.5. EPA
  truncates the concentration to 0.1 µg/m³ and rounds the index. Above
  325.4 µg/m³ the tile shows "500+".
- **NowCast AQI** is ESPHome's `aqi` platform: AQI from the current PM2.5
  and PM10 readings (the higher of the two). Despite the name it is not a
  NowCast average; the name is kept so HA history carries over.

## Offline history

When the `airq_history` package is enabled (default), HALO buffers readings
in PSRAM while Home Assistant is unreachable and flushes
`esphome.aqi_history_batch` events on reconnect. Optional AppDaemon ingest
lives under [`HomeAssistant/AppDaemon/apps/`](../../../../HomeAssistant/AppDaemon/apps/).

## MiCS-4514 gases

ESPHome's driver takes the sensor's resistance at the first reading after
boot as its baseline and reports every gas as a fixed curve of one ratio
against it. So the values are **relative to the air at boot**, not
absolute ppm: CO reads 4.2 and H2, ethanol, NH3 and CH4 read 0 when nothing
has changed. Boot the device in clean air.

Colours mark how far the ratio has moved: green under ~10 % change, yellow
to 30 %, orange to 50 %, red beyond. Treat them as "something changed in
the air", not as safety-grade CO or gas-leak alarms. Cross-sensitivity is
expected: every reducing-gas row moves together.
