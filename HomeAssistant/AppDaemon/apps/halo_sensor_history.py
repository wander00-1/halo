"""
Halo offline AQI history ingest for AppDaemon.

Listens for ``esphome.aqi_history_batch`` events fired by the device after it
reconnects to Home Assistant, and imports hourly statistics via the Home
Assistant WebSocket API (``recorder/import_statistics``).

The device sends one offline period as several paced batches that share a
``flush`` id and report the flush ``total``. Hourly means are only correct
when computed from the whole period, so batches are collected until all rows
have arrived (or no batch has come for ``flush_timeout`` seconds) and then
imported once.

The first and last hour of the offline period are skipped: those hours also
contain real readings recorded while the device was connected, and importing
an offline-only mean would overwrite them.

Imported data lands in long-term statistics (statistics graphs), not in the
History panel.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone

import aiohttp
import appdaemon.plugins.hass.hassapi as hass


DEFAULT_SENSORS = [
    # (json_key, config_arg_for_statistic_id, unit). Units must match the
    # entity's own unit or HA raises a "units changed" repair.
    ("q", "statistic_id_aqi", None),
    ("c2", "statistic_id_co2", "ppm"),
    ("n2", "statistic_id_no2", "ppm"),
    ("co", "statistic_id_co", "ppm"),
    ("h2", "statistic_id_h2", "ppm"),
    ("c4", "statistic_id_ch4", "ppm"),
    ("et", "statistic_id_ethanol", "ppm"),
    ("n3", "statistic_id_nh3", "ppm"),
    ("p1", "statistic_id_pm1", "µg/m³"),
    ("p25", "statistic_id_pm25", "µg/m³"),
    ("p4", "statistic_id_pm4", "µg/m³"),
    ("p10", "statistic_id_pm10", "µg/m³"),
    ("tm", "statistic_id_temp", "°C"),
    ("vc", "statistic_id_voc", None),
    ("rh", "statistic_id_humidity", "%"),
]


class HaloSensorHistory(hass.Hass):
    def initialize(self):
        self._device_filter = self.args.get("device_filter")
        self._flush_timeout = int(self.args.get("flush_timeout", 120))
        self._ha_url = self.args["ha_url"].rstrip("/")
        self._ha_token = self.args["ha_token"]
        self._ws_url = (
            self._ha_url.replace("https://", "wss://", 1).replace("http://", "ws://", 1)
            + "/api/websocket"
        )
        self._sensors = []
        for key, arg_name, unit in DEFAULT_SENSORS:
            entity = self.args.get(arg_name) or (
                self.args.get("statistic_id") if key == "q" else None
            )
            if entity:
                self._sensors.append((key, entity, unit))

        if not self._sensors:
            self.log(
                "No statistic_id_* entities configured; set at least statistic_id (AQI).",
                level="ERROR",
            )
            return

        # (device, flush id) -> {"rows": [...], "total": int, "timer": handle}
        self._pending = {}
        self.listen_event(self.handle_batch, self.args.get("event_type", "esphome.aqi_history_batch"))
        self.log(f"Listening for AQI history batches (sensors={len(self._sensors)})")

    async def handle_batch(self, event_name, data, kwargs):
        device = data.get("device", "unknown")
        if self._device_filter and device != self._device_filter:
            return

        try:
            readings = json.loads(data.get("readings", "[]"))
        except Exception as exc:
            self.log(f"[{device}] Bad readings JSON: {exc}", level="ERROR")
            return

        key = (device, str(data.get("flush", "")))
        entry = self._pending.setdefault(key, {"rows": [], "total": 0, "timer": None})
        entry["rows"].extend(readings)
        try:
            entry["total"] = max(entry["total"], int(data.get("total", 0)))
        except (TypeError, ValueError):
            pass

        if entry["timer"] is not None:
            await self.cancel_timer(entry["timer"])
            entry["timer"] = None

        if entry["total"] and len(entry["rows"]) >= entry["total"]:
            await self._finish(key)
        else:
            # Import what arrived if the rest never comes (HA or device dropped).
            entry["timer"] = await self.run_in(self._on_timeout, self._flush_timeout, flush_key=key)

    async def _on_timeout(self, kwargs):
        key = kwargs["flush_key"]
        entry = self._pending.get(key)
        if entry is not None:
            self.log(
                f"[{key[0]}] Flush incomplete after {self._flush_timeout}s "
                f"({len(entry['rows'])}/{entry['total']} rows); importing what arrived",
                level="WARNING",
            )
            entry["timer"] = None
            await self._finish(key)

    async def _finish(self, key):
        entry = self._pending.pop(key, None)
        if not entry or not entry["rows"]:
            return
        device = key[0]
        rows = entry["rows"]

        def hour_of(row):
            dt = datetime.fromtimestamp(int(row["ts"]), tz=timezone.utc)
            return dt.replace(minute=0, second=0, microsecond=0)

        try:
            hours = sorted({hour_of(r) for r in rows if "ts" in r})
        except Exception as exc:
            self.log(f"[{device}] Bad timestamps: {exc}", level="ERROR")
            return
        if not hours:
            return
        # Edge hours already hold real recorder data; don't overwrite them.
        skip = {hours[0], hours[-1]}

        sensor_stats = {}
        for json_key, statistic_id, unit in self._sensors:
            buckets = {}
            for row in rows:
                val = row.get(json_key)
                if val is None or "ts" not in row:
                    continue
                try:
                    val = float(val)
                    hour = hour_of(row)
                except Exception:
                    continue
                if hour in skip:
                    continue
                b = buckets.setdefault(hour, {"sum": 0.0, "count": 0, "min": val, "max": val})
                b["sum"] += val
                b["count"] += 1
                b["min"] = min(b["min"], val)
                b["max"] = max(b["max"], val)
            if buckets:
                sensor_stats[json_key] = (
                    statistic_id,
                    unit,
                    [
                        {
                            "start": hour.isoformat(),
                            "mean": b["sum"] / b["count"],
                            "min": b["min"],
                            "max": b["max"],
                        }
                        for hour, b in sorted(buckets.items())
                    ],
                )

        if not sensor_stats:
            self.log(f"[{device}] Offline period too short to import (edge hours skipped)")
            return

        try:
            await self._import_via_websocket(device, sensor_stats)
        except Exception as exc:
            self.log(f"[{device}] Import failed: {exc}", level="ERROR")

    async def _import_via_websocket(self, device: str, sensor_stats: dict) -> None:
        msg_id = 1
        async with aiohttp.ClientSession() as session:
            async with session.ws_connect(self._ws_url) as ws:
                opening = await ws.receive_json()
                if opening.get("type") != "auth_required":
                    raise RuntimeError(f"Unexpected WS open: {opening}")
                await ws.send_json({"type": "auth", "access_token": self._ha_token})
                auth = await ws.receive_json()
                if auth.get("type") != "auth_ok":
                    raise RuntimeError(f"WS auth failed: {auth}")

                for key, (statistic_id, unit, stats) in sensor_stats.items():
                    await ws.send_json(
                        {
                            "id": msg_id,
                            "type": "recorder/import_statistics",
                            "metadata": {
                                "statistic_id": statistic_id,
                                "source": "recorder",
                                "unit_of_measurement": unit,
                                "has_mean": True,
                                "has_sum": False,
                                "name": None,
                            },
                            "stats": stats,
                        }
                    )
                    result = await ws.receive_json()
                    if result.get("success") is False:
                        self.log(
                            f"[{device}] Failed {statistic_id}: {result.get('error', result)}",
                            level="ERROR",
                        )
                    else:
                        self.log(f"[{device}] Imported {len(stats)} hours → {statistic_id}")
                    msg_id += 1
