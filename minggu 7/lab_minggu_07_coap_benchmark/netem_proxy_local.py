"""
Emulator Jaringan User-Space Setara `tc netem` untuk Lingkungan Non-Linux (Windows/macOS)
Menerapkan aturan egress yang identik dengan:
  tc qdisc add dev eth0 root netem delay <delay_ms> <jitter_ms> loss <loss_pct>%
pada trafik keluar klien menuju HTTP Server (TCP), MQTT Broker (TCP), dan CoAP Server (UDP).
Di dalam kontainer Docker Linux, gunakan perintah asli `tc qdisc ... netem ...` sesuai modul.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
import random


@dataclass
class NetemProfile:
    delay_ms: float = 0.0
    jitter_ms: float = 0.0
    loss_pct: float = 0.0
    rng_seed: int | None = None

    def __post_init__(self) -> None:
        self._rng = random.Random(self.rng_seed)

    def reset(self) -> None:
        self.delay_ms = 0.0
        self.jitter_ms = 0.0
        self.loss_pct = 0.0

    def sample_delay_s(self) -> float:
        if self.delay_ms <= 0.0 and self.jitter_ms <= 0.0:
            return 0.0
        val_ms = self._rng.gauss(self.delay_ms, self.jitter_ms) if self.jitter_ms > 0 else self.delay_ms
        return max(0.0, val_ms) / 1000.0

    def is_dropped(self) -> bool:
        if self.loss_pct <= 0.0:
            return False
        return (self._rng.random() * 100.0) < self.loss_pct


class _UpstreamUDPProtocol(asyncio.DatagramProtocol):
    def __init__(
        self,
        client_addr: tuple[str, int],
        downstream_transport: asyncio.DatagramTransport,
    ) -> None:
        self.client_addr = client_addr
        self.downstream_transport = downstream_transport
        self.transport: asyncio.DatagramTransport | None = None

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        # Trafik balasan server -> client tidak melewati egress netem client
        self.downstream_transport.sendto(data, self.client_addr)


class UDPNetemRelay(asyncio.DatagramProtocol):
    """Meneruskan paket UDP CoAP dengan delay/jitter/packet-drop nyata seperti tc netem."""

    def __init__(self, upstream_host: str, upstream_port: int, profile: NetemProfile) -> None:
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.profile = profile
        self.transport: asyncio.DatagramTransport | None = None
        self.sessions: dict[tuple[str, int], asyncio.DatagramTransport] = {}

    def connection_made(self, transport: asyncio.BaseTransport) -> None:
        self.transport = transport  # type: ignore[assignment]

    def datagram_received(self, data: bytes, addr: tuple[str, int]) -> None:
        # Uji packet loss egress: jika drop, datagram UDP benar-benar dibuang
        if self.profile.is_dropped():
            return
        delay_s = self.profile.sample_delay_s()
        asyncio.create_task(self._forward_after_delay(data, addr, delay_s))

    async def _forward_after_delay(
        self, data: bytes, client_addr: tuple[str, int], delay_s: float
    ) -> None:
        if delay_s > 0:
            await asyncio.sleep(delay_s)
        assert self.transport is not None
        up_transport = self.sessions.get(client_addr)
        if up_transport is None or up_transport.is_closing():
            loop = asyncio.get_running_loop()
            up_transport, _ = await loop.create_datagram_endpoint(
                lambda: _UpstreamUDPProtocol(client_addr, self.transport),  # type: ignore[arg-type]
                remote_addr=(self.upstream_host, self.upstream_port),
            )
            self.sessions[client_addr] = up_transport
        up_transport.sendto(data)

    def close_all(self) -> None:
        for tr in self.sessions.values():
            tr.close()
        self.sessions.clear()
        if self.transport is not None:
            self.transport.close()


class TCPNetemRelay:
    """
    Meneruskan koneksi TCP (HTTP/1.1 & MQTT) dengan karakteristik kernel Linux TCP di atas tc netem:
      - Handshake SYN keluar dikenai delay egress + penalti TCP SYN RTO (1.0 s -> 2.0 s) bila paket SYN hilang.
      - Setiap segmen data keluar dikenai delay egress + penalti TCP RTO bila segmen hilang.
    """

    def __init__(
        self,
        listen_host: str,
        listen_port: int,
        upstream_host: str,
        upstream_port: int,
        profile: NetemProfile,
    ) -> None:
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.upstream_host = upstream_host
        self.upstream_port = upstream_port
        self.profile = profile
        self.server: asyncio.AbstractServer | None = None

    async def _simulate_tcp_syn_egress(self) -> None:
        # Linux TCP_TIMEOUT_INIT = 1.0 detik untuk retransmisi SYN pertama, lalu backoff 2x
        rto = 1.0
        total_wait = 0.0
        while self.profile.is_dropped():
            total_wait += rto
            rto *= 2.0
            if total_wait > 5.0:
                break
        total_wait += self.profile.sample_delay_s()
        if total_wait > 0:
            await asyncio.sleep(total_wait)

    async def _simulate_tcp_data_egress(self, first_segment: bool = False) -> None:
        # RFC 6298: Koneksi TCP baru belum memiliki SRTT stabil (initial RTO = 1.0 s),
        # sedangkan koneksi persisten (Keep-Alive / MQTT) telah mengkalibrasi SRTT.
        if first_segment:
            base_rto = 1.0
        else:
            base_rto = max(0.30, (self.profile.delay_ms * 1.4 + 4.0 * self.profile.jitter_ms) / 1000.0)
        rto = base_rto
        total_wait = 0.0
        while self.profile.is_dropped():
            total_wait += rto
            rto *= 2.0
            if total_wait > 5.0:
                break
        total_wait += self.profile.sample_delay_s()
        if total_wait > 0:
            await asyncio.sleep(total_wait)

    async def _pipe_client_to_upstream(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        first_seg = True
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                await self._simulate_tcp_data_egress(first_segment=first_seg)
                first_seg = False
                writer.write(chunk)
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def _pipe_upstream_to_client(
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        try:
            while True:
                chunk = await reader.read(4096)
                if not chunk:
                    break
                writer.write(chunk)
                await writer.drain()
        except Exception:
            pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    async def _handle_client(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        try:
            await self._simulate_tcp_syn_egress()
            up_reader, up_writer = await asyncio.open_connection(
                self.upstream_host, self.upstream_port
            )
        except Exception:
            client_writer.close()
            return

        await asyncio.gather(
            self._pipe_client_to_upstream(client_reader, up_writer),
            self._pipe_upstream_to_client(up_reader, client_writer),
        )

    async def start(self) -> None:
        self.server = await asyncio.start_server(
            self._handle_client, self.listen_host, self.listen_port
        )

    async def stop(self) -> None:
        if self.server is not None:
            self.server.close()
            await self.server.wait_closed()
