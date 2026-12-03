"""Unit test backend Lab-3 (jalankan: python -m unittest discover -s lab_minggu_05_http_websocket/tests -v)."""
from __future__ import annotations

from pathlib import Path
import sys
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from fastapi.testclient import TestClient  # noqa: E402

import main  # noqa: E402

NODE = "esp32-bengkulu-01"


def payload(seq: int = 1, **overrides):
    data = {
        "node_id": NODE,
        "seq": seq,
        "temp_c": 29.5,
        "hum_pct": 78.2,
        "water_level_cm": 85.4,
        "pump_state": "OFF",
    }
    data.update(overrides)
    return data


class BackendTestCase(unittest.TestCase):
    def setUp(self) -> None:
        main.telemetry_history.clear()
        main.device_sockets.clear()
        main.dashboard_sockets.clear()
        main.device_state.clear()
        main.pending_commands.clear()
        main.event_logs.clear()
        # Dipakai sebagai context manager agar HTTP & WebSocket berbagi satu event loop (portal)
        self.client = TestClient(main.app)
        self.client.__enter__()

    def tearDown(self) -> None:
        self.client.__exit__(None, None, None)

    # ---- Ceklis 1: 201 vs 422 ----
    def test_post_valid_returns_201(self):
        r = self.client.post("/api/v1/telemetry", json=payload())
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["status"], "accepted")
        self.assertEqual(r.json()["desired_pump_state"], "OFF")

    def test_post_invalid_temp_returns_422(self):
        r = self.client.post("/api/v1/telemetry", json=payload(temp_c=-99.0))
        self.assertEqual(r.status_code, 422)
        self.assertEqual(r.json()["detail"][0]["loc"], ["body", "temp_c"])
        self.assertEqual(len(main.telemetry_history), 0, "payload invalid tidak boleh tersimpan")

    def test_other_pydantic_bounds_return_422(self):
        for bad in (
            {"node_id": "ab"},
            {"seq": -1},
            {"hum_pct": 100.1},
            {"water_level_cm": 500.1},
            {"pump_state": "MAYBE"},
        ):
            with self.subTest(bad=bad):
                self.assertEqual(self.client.post("/api/v1/telemetry", json=payload(**bad)).status_code, 422)

    def test_latest_endpoints(self):
        self.client.post("/api/v1/telemetry", json=payload(seq=7))
        for path in ("/api/v1/telemetry/latest", "/latest"):
            r = self.client.get(path)
            self.assertEqual(r.status_code, 200)
            self.assertEqual(r.json()["latest"]["seq"], 7)

    # ---- Ceklis 3: WS push + ACK dari dashboard ----
    def test_dashboard_button_pushes_command_and_ack(self):
        with self.client.websocket_connect(f"/ws/device/{NODE}") as dev, \
                self.client.websocket_connect("/ws/dashboard") as dash:
            self.assertEqual(dash.receive_json()["type"], "INIT")
            dash.send_json({"type": "ACTUATOR_CMD", "node_id": NODE, "pump_state": "ON", "cmd_id": "c1"})
            cmd = dev.receive_json()
            self.assertEqual(cmd["type"], "ACTUATOR_CMD")
            self.assertEqual(cmd["pump_state"], "ON")
            self.assertEqual(cmd["source"], "DASHBOARD")
            self.assertEqual(dash.receive_json()["type"], "COMMAND_SENT")
            dev.send_json({"type": "ACK", "node_id": NODE, "pump_state": "ON", "cmd_id": "c1"})
            ack = dash.receive_json()
            self.assertEqual(ack["type"], "ACK")
            self.assertIsNotNone(ack["data"]["latency_ms"])
        self.assertEqual(main.device_state[NODE], "ON")
        self.assertNotIn("c1", main.pending_commands)

    def test_ws_telemetry_is_stored_with_websocket_transport(self):
        with self.client.websocket_connect(f"/ws/device/{NODE}") as dev:
            dev.send_json(payload(seq=2))
            # round-trip ACK tak dikenal untuk memastikan frame telemetri sudah diproses
            dev.send_json({"type": "ACK", "cmd_id": "sync"})
            dev.close()
        self.assertEqual(main.telemetry_history[-1]["transport"], "WEBSOCKET")

    def test_invalid_ws_frame_does_not_kill_connection(self):
        with self.client.websocket_connect(f"/ws/device/{NODE}") as dev:
            dev.send_json(payload(temp_c=-99.0))
            err = dev.receive_json()
            self.assertEqual(err["type"], "ERROR")
            self.assertEqual(err["status"], 422)
            dev.send_text("bukan json")
            self.assertEqual(dev.receive_json()["type"], "ERROR")
            self.assertIn(NODE, main.device_sockets, "koneksi harus tetap terdaftar")
        self.assertNotIn(NODE, main.device_sockets, "soket harus dibersihkan setelah putus")

    # ---- Ceklis 4: C6 Auto-Flood Guard & stats ----
    def test_auto_flood_guard_http_pushes_on(self):
        with self.client.websocket_connect(f"/ws/device/{NODE}") as dev:
            r = self.client.post("/api/v1/telemetry", json=payload(water_level_cm=150.0))
            self.assertEqual(r.status_code, 201)
            body = r.json()
            self.assertTrue(body["alert"])
            self.assertTrue(body["auto_flood_guard"])
            self.assertEqual(body["desired_pump_state"], "ON")
            cmd = dev.receive_json()
            self.assertEqual(cmd["source"], "AUTO_FLOOD_GUARD")
            self.assertEqual(cmd["pump_state"], "ON")

    def test_auto_flood_guard_not_triggered_below_threshold(self):
        r = self.client.post("/api/v1/telemetry", json=payload(water_level_cm=149.99))
        self.assertFalse(r.json()["auto_flood_guard"])
        self.assertEqual(main.event_logs, [])

    def test_auto_flood_guard_ws_path(self):
        with self.client.websocket_connect(f"/ws/device/{NODE}") as dev:
            dev.send_json(payload(seq=4, water_level_cm=200.0))
            cmd = dev.receive_json()
            self.assertEqual(cmd["source"], "AUTO_FLOOD_GUARD")

    def test_flood_without_device_does_not_leak_pending(self):
        self.client.post("/api/v1/telemetry", json=payload(water_level_cm=180.0))
        self.assertEqual(main.pending_commands, {})
        self.assertEqual(main.device_state[NODE], "ON")

    def test_stats_empty(self):
        r = self.client.get("/api/v1/stats").json()
        self.assertEqual(r["count"], 0)
        self.assertIsNone(r["water_level_cm"]["avg"])

    def test_stats_uses_only_last_50_records(self):
        # 60 rekaman: 0..59 cm -> 50 terakhir = 10..59
        for i in range(60):
            self.client.post("/api/v1/telemetry", json=payload(seq=i, water_level_cm=float(i)))
        r = self.client.get("/api/v1/stats").json()
        self.assertEqual(r["count"], 50)
        self.assertEqual(r["water_level_cm"]["min"], 10.0)
        self.assertEqual(r["water_level_cm"]["max"], 59.0)
        self.assertEqual(r["water_level_cm"]["avg"], 34.5)


if __name__ == "__main__":
    unittest.main(verbosity=2)
