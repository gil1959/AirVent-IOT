"""
Lab-5 Minggu 7 — Server CoAP (RFC 7252) & Observe (RFC 7641) berbasis aiocoap
Termasuk:
  1. /.well-known/core      -> Resource Discovery (RFC 6690)
  2. /sensor/water          -> ObservableResource (RFC 7641 push tiap 3 detik + GET/POST)
  3. /actuator/siren        -> Kendali aktuator sirene banjir (GET/PUT ON|OFF)
  4. /sensor/battery        -> Modifikasi Soal C6 (GET tegangan & %, PUT low_batt_v)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import random
import sys
import time

import aiocoap
import aiocoap.resource as resource

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
LOGGER = logging.getLogger("coap-server")


class WaterLevelResource(resource.ObservableResource):
    """Resource sensor tinggi muka air DAS Bengkulu dengan dukungan RFC 7641 Observe."""

    def __init__(self) -> None:
        super().__init__()
        self.seq: int = 0
        self.water_cm: float = 128.4

    def get_link_description(self) -> dict[str, str]:
        return {"title": "Water Sensor", "rt": "unib.sensor.water", "obs": "", "ct": "50"}

    def _build_payload(self) -> bytes:
        status = "SIAGA_BANJIR" if self.water_cm >= 155.0 else "NORMAL"
        data = {
            "node": "das-bengkulu-01",
            "seq": self.seq,
            "water_cm": self.water_cm,
            "status": status,
            "ts": round(time.time(), 2),
        }
        return json.dumps(data, separators=(",", ":")).encode("utf-8")

    async def periodic_notify(self) -> None:
        while True:
            await asyncio.sleep(3.0)
            self.seq += 1
            self.water_cm = round(115.0 + random.uniform(0.0, 55.0), 1)
            self.updated_state()  # Dorong notifikasi otomatis ke seluruh observer RFC 7641!

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        return aiocoap.Message(
            code=aiocoap.CONTENT,
            payload=self._build_payload(),
            content_format=50,
        )

    async def render_post(self, request: aiocoap.Message) -> aiocoap.Message:
        return aiocoap.Message(
            code=aiocoap.CREATED,
            payload=b'{"ok":true}',
            content_format=50,
        )


class SirenActuatorResource(resource.Resource):
    """Resource aktuator sirene peringatan dini banjir (/actuator/siren)."""

    def __init__(self) -> None:
        super().__init__()
        self.state: str = "OFF"
        self.updated_at: float = time.time()

    def get_link_description(self) -> dict[str, str]:
        return {
            "title": "Flood Siren Actuator",
            "rt": "unib.actuator.siren",
            "if": "core.a",
            "ct": "50",
        }

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        payload = json.dumps(
            {
                "actuator": "siren",
                "state": self.state,
                "updated_at": round(self.updated_at, 2),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CONTENT, payload=payload, content_format=50)

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        raw = request.payload.decode("utf-8", errors="replace").strip()
        desired = raw.upper()
        if raw.startswith("{"):
            try:
                parsed = json.loads(raw)
                desired = str(parsed.get("state", "")).strip().upper()
            except json.JSONDecodeError:
                return aiocoap.Message(
                    code=aiocoap.BAD_REQUEST,
                    payload=b'{"error":"invalid_json"}',
                    content_format=50,
                )

        if desired not in {"ON", "OFF"}:
            return aiocoap.Message(
                code=aiocoap.BAD_REQUEST,
                payload=b'{"error":"state_must_be_ON_or_OFF"}',
                content_format=50,
            )

        self.state = desired
        self.updated_at = time.time()
        LOGGER.info("Actuator /actuator/siren diubah menjadi: %s", self.state)
        resp_payload = json.dumps(
            {
                "ok": True,
                "actuator": "siren",
                "state": self.state,
                "updated_at": round(self.updated_at, 2),
            },
            separators=(",", ":"),
        ).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CHANGED, payload=resp_payload, content_format=50)


class BatterySensorResource(resource.Resource):
    """
    Soal C6 [Mencipta] — Resource /sensor/battery:
      - GET: Mengembalikan tegangan baterai (voltage_v), persentase daya (percentage),
             ambang peringatan (low_batt_v), serta status peringatan (low_batt_alert).
      - PUT: Mengubah ambang batas peringatan baterai lemah (low_batt_v).
    """

    MIN_V = 3.00
    MAX_V = 4.20

    def __init__(self) -> None:
        super().__init__()
        self.voltage_v: float = 3.76
        self.low_batt_v: float = 3.30
        self.updated_at: float = time.time()

    def get_link_description(self) -> dict[str, str]:
        return {
            "title": "Battery Monitor",
            "rt": "unib.sensor.battery",
            "if": "core.s",
            "ct": "50",
        }

    def _calc_percentage(self, voltage: float) -> float:
        pct = (voltage - self.MIN_V) / (self.MAX_V - self.MIN_V) * 100.0
        return round(max(0.0, min(100.0, pct)), 1)

    def _build_status(self) -> dict[str, object]:
        # Simulasi fluktuasi mikro pembacaan ADC baterai +-0.01 V
        current_v = round(self.voltage_v + random.uniform(-0.01, 0.01), 2)
        pct = self._calc_percentage(current_v)
        return {
            "node": "das-bengkulu-01",
            "voltage_v": current_v,
            "percentage": pct,
            "low_batt_v": self.low_batt_v,
            "low_batt_alert": current_v <= self.low_batt_v,
            "ts": round(time.time(), 2),
        }

    async def render_get(self, request: aiocoap.Message) -> aiocoap.Message:
        payload = json.dumps(self._build_status(), separators=(",", ":")).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CONTENT, payload=payload, content_format=50)

    async def render_put(self, request: aiocoap.Message) -> aiocoap.Message:
        raw = request.payload.decode("utf-8", errors="replace").strip()
        try:
            if raw.startswith("{"):
                body = json.loads(raw)
                if "low_batt_v" not in body:
                    raise ValueError("Field 'low_batt_v' wajib disertakan")
                new_threshold = float(body["low_batt_v"])
            else:
                new_threshold = float(raw)
        except (ValueError, TypeError, json.JSONDecodeError) as exc:
            err = json.dumps({"ok": False, "error": f"Invalid payload: {exc}"}).encode("utf-8")
            return aiocoap.Message(code=aiocoap.BAD_REQUEST, payload=err, content_format=50)

        if not (2.50 <= new_threshold <= 4.20):
            err = json.dumps(
                {"ok": False, "error": "low_batt_v harus berada pada rentang 2.50 - 4.20 V"}
            ).encode("utf-8")
            return aiocoap.Message(code=aiocoap.BAD_REQUEST, payload=err, content_format=50)

        self.low_batt_v = round(new_threshold, 2)
        self.updated_at = time.time()
        LOGGER.info("Ambang baterai lemah (low_batt_v) diperbarui menjadi %.2f V", self.low_batt_v)

        status = self._build_status()
        status["ok"] = True
        payload = json.dumps(status, separators=(",", ":")).encode("utf-8")
        return aiocoap.Message(code=aiocoap.CHANGED, payload=payload, content_format=50)


async def run_server(host: str, port: int) -> None:
    root = resource.Site()

    water_res = WaterLevelResource()
    siren_res = SirenActuatorResource()
    battery_res = BatterySensorResource()

    # Registrasi standar CoRE Link Format Discovery (RFC 6690)
    root.add_resource(
        [".well-known", "core"],
        resource.WKCResource(root.get_resources_as_linkheader),
    )
    root.add_resource(["sensor", "water"], water_res)
    root.add_resource(["actuator", "siren"], siren_res)
    root.add_resource(["sensor", "battery"], battery_res)

    bind_addr = (host, port)
    await aiocoap.Context.create_server_context(root, bind=bind_addr)
    LOGGER.info("CoAP Server aktif pada coap://%s:%d", host, port)
    LOGGER.info("Resource terdaftar: /.well-known/core, /sensor/water, /actuator/siren, /sensor/battery")

    notify_task = asyncio.create_task(water_res.periodic_notify())
    try:
        await asyncio.get_running_loop().create_future()
    finally:
        notify_task.cancel()


def main() -> None:
    parser = argparse.ArgumentParser(description="Lab-5 CoAP Server (aiocoap)")
    default_host = "127.0.0.1" if sys.platform == "win32" else "0.0.0.0"
    parser.add_argument("--host", default=default_host, help="Bind IP address")
    parser.add_argument("--port", type=int, default=5683, help="CoAP UDP port")
    args = parser.parse_args()

    try:
        asyncio.run(run_server(args.host, args.port))
    except KeyboardInterrupt:
        LOGGER.info("CoAP Server dihentikan.")


if __name__ == "__main__":
    main()
