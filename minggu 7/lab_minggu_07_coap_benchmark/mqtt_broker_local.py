"""
Broker MQTT 3.1.1 Ringan Berbasis Python asyncio (Fallback Lokal Non-Docker)
Digunakan otomatis oleh local_experiment_runner.py apabila Docker/Mosquitto belum terpasang
di laptop Windows praktikan. Pada lingkungan Docker Compose tetap menggunakan eclipse-mosquitto:2.
Mendukung: CONNECT, CONNACK, SUBSCRIBE, SUBACK, PUBLISH (QoS 0 & QoS 1 + PUBACK), PINGREQ, DISCONNECT.
"""

from __future__ import annotations

import argparse
import asyncio
import logging

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] mqtt-local: %(message)s")
LOGGER = logging.getLogger("mqtt-local")


def _encode_remaining_length(length: int) -> bytes:
    out = bytearray()
    while True:
        encoded = length % 128
        length //= 128
        if length > 0:
            encoded |= 0x80
        out.append(encoded)
        if length == 0:
            break
    return bytes(out)


async def _read_remaining_length(reader: asyncio.StreamReader) -> int:
    multiplier = 1
    value = 0
    while True:
        byte_data = await reader.readexactly(1)
        encoded = byte_data[0]
        value += (encoded & 127) * multiplier
        if (encoded & 128) == 0:
            return value
        multiplier *= 128
        if multiplier > 128 * 128 * 128:
            raise ValueError("Malformed Remaining Length")


class LocalMQTTBroker:
    def __init__(self) -> None:
        # topic -> set of (writer, sub_qos)
        self.subscriptions: dict[str, set[tuple[asyncio.StreamWriter, int]]] = {}
        self.next_pkt_id: int = 1

    def _remove_writer(self, writer: asyncio.StreamWriter) -> None:
        for subs in self.subscriptions.values():
            to_remove = [item for item in subs if item[0] is writer]
            for item in to_remove:
                subs.discard(item)

    def _build_publish(self, topic: str, payload: bytes, qos: int) -> bytes:
        topic_bytes = topic.encode("utf-8")
        var_hdr = len(topic_bytes).to_bytes(2, "big") + topic_bytes
        if qos > 0:
            pkt_id = self.next_pkt_id
            self.next_pkt_id = (self.next_pkt_id % 65535) + 1
            var_hdr += pkt_id.to_bytes(2, "big")
        body = var_hdr + payload
        flags = (qos & 0x03) << 1
        fixed = bytes([0x30 | flags]) + _encode_remaining_length(len(body))
        return fixed + body

    async def handle_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            while True:
                first = await reader.read(1)
                if not first:
                    break
                pkt_type = (first[0] & 0xF0) >> 4
                flags = first[0] & 0x0F
                rem_len = await _read_remaining_length(reader)
                body = await reader.readexactly(rem_len) if rem_len > 0 else b""

                if pkt_type == 1:  # CONNECT
                    # CONNACK: Session Present=0, Return Code=0 (Accepted)
                    writer.write(b"\x20\x02\x00\x00")
                    await writer.drain()

                elif pkt_type == 8:  # SUBSCRIBE
                    pkt_id = int.from_bytes(body[0:2], "big")
                    idx = 2
                    granted: list[int] = []
                    while idx < len(body):
                        tlen = int.from_bytes(body[idx : idx + 2], "big")
                        idx += 2
                        topic = body[idx : idx + tlen].decode("utf-8")
                        idx += tlen
                        req_qos = min(1, body[idx] & 0x03)
                        idx += 1
                        self.subscriptions.setdefault(topic, set()).add((writer, req_qos))
                        granted.append(req_qos)
                    suback_body = pkt_id.to_bytes(2, "big") + bytes(granted)
                    writer.write(b"\x90" + _encode_remaining_length(len(suback_body)) + suback_body)
                    await writer.drain()

                elif pkt_type == 3:  # PUBLISH
                    qos = (flags >> 1) & 0x03
                    tlen = int.from_bytes(body[0:2], "big")
                    idx = 2 + tlen
                    topic = body[2:idx].decode("utf-8")
                    pkt_id = 0
                    if qos > 0:
                        pkt_id = int.from_bytes(body[idx : idx + 2], "big")
                        idx += 2
                    payload = body[idx:]

                    if qos == 1:
                        # PUBACK
                        writer.write(b"\x40\x02" + pkt_id.to_bytes(2, "big"))
                        await writer.drain()

                    # Teruskan ke seluruh subscriber topik tersebut
                    targets = list(self.subscriptions.get(topic, set()))
                    for sub_writer, sub_qos in targets:
                        eff_qos = min(qos, sub_qos)
                        out_pkt = self._build_publish(topic, payload, eff_qos)
                        try:
                            sub_writer.write(out_pkt)
                            await sub_writer.drain()
                        except Exception:
                            self._remove_writer(sub_writer)

                elif pkt_type == 4:  # PUBACK dari subscriber
                    pass

                elif pkt_type == 12:  # PINGREQ
                    writer.write(b"\xD0\x00")
                    await writer.drain()

                elif pkt_type == 14:  # DISCONNECT
                    break
        except (asyncio.IncompleteReadError, ConnectionError):
            pass
        finally:
            self._remove_writer(writer)
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass


async def run_broker(host: str, port: int) -> None:
    broker = LocalMQTTBroker()
    server = await asyncio.start_server(broker.handle_client, host, port)
    LOGGER.info("Local MQTT 3.1.1 Broker aktif pada %s:%d", host, port)
    async with server:
        await server.serve_forever()


def main() -> None:
    parser = argparse.ArgumentParser(description="Local MQTT 3.1.1 Broker")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    args = parser.parse_args()
    asyncio.run(run_broker(args.host, args.port))


if __name__ == "__main__":
    main()
