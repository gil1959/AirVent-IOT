#!/usr/bin/env python3
"""Subscriber verifikasi: dekode payload Protobuf dari broker lokal."""
import os
import sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

import paho.mqtt.client as mqtt
import telemetry_pb2

HOST = os.getenv("MQTT_HOST", "localhost")
PORT = int(os.getenv("MQTT_PORT", "1883"))
TOPIC = os.getenv("MQTT_TOPIC", "unib/iot/telemetry/proto")


def on_message(c, u, msg):
    p = telemetry_pb2.TelemetryPacket()
    p.ParseFromString(msg.payload)
    print(f"[{len(msg.payload)}B] node={p.node_id} seq={p.seq} temp={p.temp:.2f} "
          f"hum={p.hum:.1f} lux={p.lux} bat={p.battery:.2f} status={p.status}", flush=True)


c = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
c.on_connect = lambda c, u, f, rc, p=None: c.subscribe(TOPIC, qos=1)
c.on_message = on_message
c.connect(HOST, PORT)
print(f"subscribe {TOPIC} @ {HOST}:{PORT} ... (Ctrl+C untuk berhenti)")
c.loop_forever()
