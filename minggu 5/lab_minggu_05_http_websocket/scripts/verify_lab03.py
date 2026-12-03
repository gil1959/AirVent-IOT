from __future__ import annotations

import asyncio
import base64
from dataclasses import dataclass, field
import hashlib
import json
from pathlib import Path
import socket
import struct
import subprocess
import sys
import threading
import time
from typing import Any

import httpx
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from playwright.sync_api import sync_playwright


ROOT_DIR = Path(__file__).resolve().parents[2]
LAB_DIR = Path(__file__).resolve().parents[1]
BACKEND_DIR = LAB_DIR / "backend"
CAPTURES_DIR = LAB_DIR / "captures"
SCREENSHOTS_DIR = ROOT_DIR / "docs" / "screenshots"


@dataclass
class TcpSegmentRecord:
    timestamp: float
    conn_id: int
    src_port: int
    dst_port: int
    direction: str  # "C2S" or "S2C"
    payload: bytes


@dataclass
class ConnState:
    conn_id: int
    client_port: int
    c2s_buf: bytearray = field(default_factory=bytearray)
    s2c_buf: bytearray = field(default_factory=bytearray)


class TcpLoopbackTap:
    """Transparent async TCP proxy on 127.0.0.1:listen_port -> target_port that records exact wire traffic."""

    def __init__(self, listen_host: str = "127.0.0.1", listen_port: int = 8000, target_port: int = 8001):
        self.listen_host = listen_host
        self.listen_port = listen_port
        self.target_port = target_port
        self.segments: list[TcpSegmentRecord] = []
        self._conn_seq = 0
        self._loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self._stop_event: asyncio.Event | None = None
        self._ready = threading.Event()
        self._start_error: BaseException | None = None
        self._lock = threading.Lock()

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run_thread, daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout=10.0):
            raise RuntimeError("TcpLoopbackTap gagal start dalam 10 detik.")
        if self._start_error is not None:
            raise RuntimeError(f"TcpLoopbackTap gagal bind: {self._start_error}") from self._start_error

    def stop(self) -> None:
        if self._loop and self._stop_event:
            self._loop.call_soon_threadsafe(self._stop_event.set)
        if self._thread:
            self._thread.join(timeout=5.0)

    def _run_thread(self) -> None:
        try:
            asyncio.run(self._serve())
        except BaseException as exc:
            self._start_error = exc
            self._ready.set()

    async def _serve(self) -> None:
        self._loop = asyncio.get_running_loop()
        self._stop_event = asyncio.Event()
        server = await asyncio.start_server(self._handle_client, self.listen_host, self.listen_port)
        self._ready.set()
        async with server:
            await self._stop_event.wait()

    async def _handle_client(
        self, client_reader: asyncio.StreamReader, client_writer: asyncio.StreamWriter
    ) -> None:
        peer = client_writer.get_extra_info("peername")
        client_port = int(peer[1]) if peer else 50000
        with self._lock:
            self._conn_seq += 1
            conn_id = self._conn_seq

        try:
            srv_reader, srv_writer = await asyncio.open_connection(self.listen_host, self.target_port)
        except Exception:
            client_writer.close()
            return

        async def pipe(
            reader: asyncio.StreamReader,
            writer: asyncio.StreamWriter,
            direction: str,
        ) -> None:
            src_port = client_port if direction == "C2S" else self.listen_port
            dst_port = self.listen_port if direction == "C2S" else client_port
            try:
                while True:
                    data = await reader.read(65536)
                    if not data:
                        break
                    rec = TcpSegmentRecord(
                        timestamp=time.time(),
                        conn_id=conn_id,
                        src_port=src_port,
                        dst_port=dst_port,
                        direction=direction,
                        payload=data,
                    )
                    with self._lock:
                        self.segments.append(rec)
                    writer.write(data)
                    await writer.drain()
            except Exception:
                pass
            finally:
                try:
                    writer.close()
                except Exception:
                    pass

        await asyncio.gather(
            pipe(client_reader, srv_writer, "C2S"),
            pipe(srv_reader, client_writer, "S2C"),
        )


def _ip_checksum(header: bytes) -> int:
    if len(header) % 2 == 1:
        header += b"\x00"
    total = 0
    for i in range(0, len(header), 2):
        total += (header[i] << 8) + header[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def _tcp_checksum(src_ip: bytes, dst_ip: bytes, tcp_segment: bytes) -> int:
    pseudo = src_ip + dst_ip + struct.pack("!BBH", 0, 6, len(tcp_segment))
    data = pseudo + tcp_segment
    if len(data) % 2 == 1:
        data += b"\x00"
    total = 0
    for i in range(0, len(data), 2):
        total += (data[i] << 8) + data[i + 1]
    while total >> 16:
        total = (total & 0xFFFF) + (total >> 16)
    return (~total) & 0xFFFF


def write_loopback_pcap(segments: list[TcpSegmentRecord], out_path: Path) -> None:
    """Write a valid Wireshark LINKTYPE_NULL (Loopback) .pcap file with IPv4/TCP headers."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    loopback_ip = socket.inet_aton("127.0.0.1")

    # Track per-connection TCP sequence numbers so Wireshark's stream reassembly works seamlessly
    conn_seq: dict[int, dict[str, int]] = {}
    ip_id = 1

    with out_path.open("wb") as f:
        # Global PCAP header: magic, v2.4, tz, sigfigs, snaplen=65535, network=0 (LINKTYPE_NULL)
        f.write(struct.pack("<IHHiIII", 0xA1B2C3D4, 2, 4, 0, 0, 65535, 0))

        def emit_pkt(ts: float, src_port: int, dst_port: int, seq: int, ack: int, flags: int, payload: bytes) -> None:
            nonlocal ip_id
            # Chunk large payloads into max 1460-byte TCP segments if needed (except typical small IoT packets)
            tcp_hdr_no_csum = struct.pack(
                "!HHIIBBHHH",
                src_port,
                dst_port,
                seq & 0xFFFFFFFF,
                ack & 0xFFFFFFFF,
                (5 << 4),
                flags,
                65535,
                0,
                0,
            )
            csum_tcp = _tcp_checksum(loopback_ip, loopback_ip, tcp_hdr_no_csum + payload)
            tcp_hdr = struct.pack(
                "!HHIIBBHHH",
                src_port,
                dst_port,
                seq & 0xFFFFFFFF,
                ack & 0xFFFFFFFF,
                (5 << 4),
                flags,
                65535,
                csum_tcp,
                0,
            )
            total_ip_len = 20 + len(tcp_hdr) + len(payload)
            ip_hdr_no_csum = struct.pack(
                "!BBHHHBBH4s4s",
                0x45,
                0,
                total_ip_len,
                ip_id & 0xFFFF,
                0x4000,
                64,
                6,
                0,
                loopback_ip,
                loopback_ip,
            )
            ip_id += 1
            csum_ip = _ip_checksum(ip_hdr_no_csum)
            ip_hdr = struct.pack(
                "!BBHHHBBH4s4s",
                0x45,
                0,
                total_ip_len,
                (ip_id - 1) & 0xFFFF,
                0x4000,
                64,
                6,
                csum_ip,
                loopback_ip,
                loopback_ip,
            )
            # LINKTYPE_NULL AF_INET = 2 in host byte order (<I on Windows x86/x64)
            frame = struct.pack("<I", 2) + ip_hdr + tcp_hdr + payload
            ts_sec = int(ts)
            ts_usec = int((ts - ts_sec) * 1_000_000)
            f.write(struct.pack("<IIII", ts_sec, ts_usec, len(frame), len(frame)))
            f.write(frame)

        for seg in segments:
            if seg.conn_id not in conn_seq:
                c_seq = 1000 + seg.conn_id * 10000
                s_seq = 500000 + seg.conn_id * 10000
                c_port = seg.src_port if seg.direction == "C2S" else seg.dst_port
                s_port = seg.dst_port if seg.direction == "C2S" else seg.src_port
                # Emit TCP 3-way handshake
                t0 = seg.timestamp - 0.0003
                emit_pkt(t0, c_port, s_port, c_seq, 0, 0x02, b"")  # SYN
                c_seq += 1
                emit_pkt(t0 + 0.0001, s_port, c_port, s_seq, c_seq, 0x12, b"")  # SYN-ACK
                s_seq += 1
                emit_pkt(t0 + 0.0002, c_port, s_port, c_seq, s_seq, 0x10, b"")  # ACK
                conn_seq[seg.conn_id] = {"c_seq": c_seq, "s_seq": s_seq}

            st = conn_seq[seg.conn_id]
            offset = 0
            data = seg.payload
            while offset < len(data):
                chunk = data[offset : offset + 16384]
                if seg.direction == "C2S":
                    emit_pkt(seg.timestamp, seg.src_port, seg.dst_port, st["c_seq"], st["s_seq"], 0x18, chunk)
                    st["c_seq"] += len(chunk)
                else:
                    emit_pkt(seg.timestamp, seg.src_port, seg.dst_port, st["s_seq"], st["c_seq"], 0x18, chunk)
                    st["s_seq"] += len(chunk)
                offset += len(chunk)


def parse_ws_frames(raw: bytes) -> list[dict[str, Any]]:
    frames: list[dict[str, Any]] = []
    idx = 0
    while idx + 2 <= len(raw):
        b1 = raw[idx]
        b2 = raw[idx + 1]
        fin = bool(b1 & 0x80)
        opcode = b1 & 0x0F
        masked = bool(b2 & 0x80)
        length = b2 & 0x7F
        hdr_len = 2
        if length == 126:
            if idx + 4 > len(raw):
                break
            length = struct.unpack("!H", raw[idx + 2 : idx + 4])[0]
            hdr_len = 4
        elif length == 127:
            if idx + 10 > len(raw):
                break
            length = struct.unpack("!Q", raw[idx + 2 : idx + 10])[0]
            hdr_len = 10

        mask_key = b""
        if masked:
            if idx + hdr_len + 4 > len(raw):
                break
            mask_key = raw[idx + hdr_len : idx + hdr_len + 4]
            hdr_len += 4

        if idx + hdr_len + length > len(raw):
            break

        payload_raw = raw[idx + hdr_len : idx + hdr_len + length]
        if masked:
            unmasked = bytes(payload_raw[i] ^ mask_key[i % 4] for i in range(length))
        else:
            unmasked = payload_raw

        frames.append(
            {
                "fin": fin,
                "opcode": opcode,
                "masked": masked,
                "mask_key_hex": mask_key.hex() if mask_key else None,
                "ws_header_bytes": hdr_len,
                "payload_bytes": length,
                "total_ws_frame_bytes": hdr_len + length,
                "total_loopback_frame_bytes": 44 + hdr_len + length,
                "text": unmasked.decode("utf-8", errors="replace") if opcode == 1 else "",
            }
        )
        idx += hdr_len + length
    return frames


def analyze_captured_traffic(segments: list[TcpSegmentRecord]) -> dict[str, Any]:
    """Dissect HTTP 101 Upgrade, HTTP POST /api/v1/telemetry, and WebSocket Text Frames."""
    by_conn: dict[int, list[TcpSegmentRecord]] = {}
    for s in segments:
        by_conn.setdefault(s.conn_id, []).append(s)

    ws_handshake: dict[str, Any] | None = None
    http_posts: list[dict[str, Any]] = []
    ws_c2s_telemetry: list[dict[str, Any]] = []
    ws_s2c_commands: list[dict[str, Any]] = []
    ws_c2s_acks: list[dict[str, Any]] = []

    for conn_id, segs in by_conn.items():
        c2s_stream = b"".join(s.payload for s in segs if s.direction == "C2S")
        s2c_stream = b"".join(s.payload for s in segs if s.direction == "S2C")

        # Batas offset tiap segmen TCP C2S agar bisa dihitung berapa frame Wireshark per request
        c2s_bounds: list[tuple[int, int]] = []
        _off = 0
        for s in segs:
            if s.direction == "C2S":
                c2s_bounds.append((_off, _off + len(s.payload)))
                _off += len(s.payload)

        def frames_for_range(start: int, end: int) -> list[int]:
            return [
                44 + (min(end, b_end) - max(start, b_start))
                for b_start, b_end in c2s_bounds
                if b_start < end and b_end > start
            ]

        # 1. Detect device WebSocket connection (/ws/device/)
        if c2s_stream.startswith(b"GET /ws/device/"):
            sep_c = c2s_stream.find(b"\r\n\r\n")
            sep_s = s2c_stream.find(b"\r\n\r\n")
            req_text = c2s_stream[:sep_c].decode("utf-8", errors="replace") if sep_c != -1 else ""
            resp_text = s2c_stream[:sep_s].decode("utf-8", errors="replace") if sep_s != -1 else ""

            sec_key = ""
            for line in req_text.splitlines():
                if line.lower().startswith("sec-websocket-key:"):
                    sec_key = line.split(":", 1)[1].strip()
            sec_accept = ""
            for line in resp_text.splitlines():
                if line.lower().startswith("sec-websocket-accept:"):
                    sec_accept = line.split(":", 1)[1].strip()

            expected_accept = ""
            if sec_key:
                guid = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
                expected_accept = base64.b64encode(
                    hashlib.sha1((sec_key + guid).encode("ascii")).digest()
                ).decode("ascii")

            ws_handshake = {
                "conn_id": conn_id,
                "request_raw": req_text,
                "response_raw": resp_text,
                "sec_websocket_key": sec_key,
                "sec_websocket_accept": sec_accept,
                "expected_accept_verified": bool(sec_key and sec_accept == expected_accept),
                "request_loopback_frame_bytes": 44 + sep_c + 4 if sep_c != -1 else None,
                "response_loopback_frame_bytes": 44 + sep_s + 4 if sep_s != -1 else None,
            }

            if sep_c != -1:
                c2s_frames = parse_ws_frames(c2s_stream[sep_c + 4 :])
                for fr in c2s_frames:
                    if fr["opcode"] == 1:
                        try:
                            obj = json.loads(fr["text"])
                        except Exception:
                            continue
                        if obj.get("type") == "ACK":
                            ws_c2s_acks.append({**fr, "json": obj})
                        elif "water_level_cm" in obj:
                            ws_c2s_telemetry.append({**fr, "json": obj})

            if sep_s != -1:
                s2c_frames = parse_ws_frames(s2c_stream[sep_s + 4 :])
                for fr in s2c_frames:
                    if fr["opcode"] == 1:
                        try:
                            obj = json.loads(fr["text"])
                        except Exception:
                            continue
                        if obj.get("type") == "ACTUATOR_CMD":
                            ws_s2c_commands.append({**fr, "json": obj})

        # 2. Detect HTTP POST /api/v1/telemetry requests on any connection
        pos = 0
        while True:
            idx = c2s_stream.find(b"POST /api/v1/telemetry HTTP/1.1\r\n", pos)
            if idx == -1:
                break
            hdr_end = c2s_stream.find(b"\r\n\r\n", idx)
            if hdr_end == -1:
                break
            header_bytes = c2s_stream[idx : hdr_end + 4]
            header_text = header_bytes.decode("utf-8", errors="replace")
            content_len = 0
            for line in header_text.splitlines():
                if line.lower().startswith("content-length:"):
                    content_len = int(line.split(":", 1)[1].strip())
            body_start = hdr_end + 4
            body_bytes = c2s_stream[body_start : body_start + content_len]
            if len(body_bytes) == content_len and content_len > 0:
                try:
                    obj = json.loads(body_bytes.decode("utf-8"))
                except Exception:
                    obj = {}
                # Only include simulator-format payloads that have seq >= 1 and realistic temp
                frame_lengths = frames_for_range(idx, body_start + content_len)
                http_posts.append(
                    {
                        "conn_id": conn_id,
                        "http_header_bytes": len(header_bytes),
                        "payload_bytes": len(body_bytes),
                        "total_app_bytes": len(header_bytes) + len(body_bytes),
                        "total_loopback_frame_bytes": 44 + len(header_bytes) + len(body_bytes),
                        "tcp_segments": len(frame_lengths),
                        "wire_frame_lengths": frame_lengths,
                        "wire_total_bytes": sum(frame_lengths),
                        "header_text": header_text.strip(),
                        "body_text": body_bytes.decode("utf-8", errors="replace"),
                        "json": obj,
                    }
                )
            pos = body_start + content_len

    # Paket HTTP POST dari simulator (JSON kompak tanpa spasi, bukan Swagger/uji banjir seq 99)
    sim_http_posts = [
        p for p in http_posts
        if p["json"].get("node_id") == "esp32-bengkulu-01"
        and " " not in p["body_text"]
        and 1 <= p["json"].get("seq", 0) <= 50
    ]
    # Representatif = POST yang header+body-nya muat dalam 1 segmen TCP (1 baris Wireshark)
    rep_http = next(
        (p for p in sim_http_posts if p["tcp_segments"] == 1),
        sim_http_posts[0] if sim_http_posts else (http_posts[-1] if http_posts else None),
    )
    split_http = next((p for p in sim_http_posts if p["tcp_segments"] > 1), None)
    rep_ws = ws_c2s_telemetry[0] if ws_c2s_telemetry else None
    rep_ws_cmd = ws_s2c_commands[0] if ws_s2c_commands else None
    rep_ws_ack = ws_c2s_acks[0] if ws_c2s_acks else None

    return {
        "ws_handshake": ws_handshake,
        "http_post_count": len(http_posts),
        "sim_http_post_count": len(sim_http_posts),
        "sim_http_post_single_segment": sum(1 for p in sim_http_posts if p["tcp_segments"] == 1),
        "sim_http_post_split_segments": sum(1 for p in sim_http_posts if p["tcp_segments"] > 1),
        "ws_telemetry_count": len(ws_c2s_telemetry),
        "ws_cmd_count": len(ws_s2c_commands),
        "ws_ack_count": len(ws_c2s_acks),
        "representative_http_post": rep_http,
        "example_split_http_post": split_http,
        "representative_ws_telemetry": rep_ws,
        "representative_ws_cmd": rep_ws_cmd,
        "representative_ws_ack": rep_ws_ack,
    }


def render_wireshark_analysis_image(analysis: dict[str, Any], out_path: Path) -> None:
    """Render a clean Wireshark-style packet inspection & overhead comparison diagram."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig = plt.figure(figsize=(13.5, 8.2), dpi=150)
    fig.patch.set_facecolor("#0f172a")

    gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 1.0], hspace=0.28, wspace=0.18)

    # Top full-width: Packet List + Filter Bar
    ax_list = fig.add_subplot(gs[0, :])
    ax_list.set_facecolor("#111827")
    ax_list.axis("off")

    hs = analysis.get("ws_handshake") or {}
    hp = analysis.get("representative_http_post") or {}
    wt = analysis.get("representative_ws_telemetry") or {}
    wc = analysis.get("representative_ws_cmd") or {}
    wa = analysis.get("representative_ws_ack") or {}

    ax_list.text(
        0.01, 0.96,
        "Analisis Paket lab03_loopback.pcap (format Wireshark LINKTYPE_NULL) — setara filter: tcp.port == 8000 && (http || websocket)",
        color="#38bdf8", fontsize=11.5, fontweight="bold", va="top", family="monospace"
    )

    rows = [
        ("No.", "Source", "Destination", "Protocol", "Length", "Info"),
        ("1", "127.0.0.1", "127.0.0.1", "HTTP", str(hs.get("request_loopback_frame_bytes", "-")),
         "GET /ws/device/esp32-bengkulu-01 HTTP/1.1 (Upgrade: websocket)"),
        ("2", "127.0.0.1", "127.0.0.1", "HTTP", str(hs.get("response_loopback_frame_bytes", "-")),
         "HTTP/1.1 101 Switching Protocols (Sec-WebSocket-Accept verified)"),
        ("3", "127.0.0.1", "127.0.0.1", "HTTP/JSON", str(hp.get("total_loopback_frame_bytes", "-")),
         f"POST /api/v1/telemetry HTTP/1.1 — seq=#{hp.get('json', {}).get('seq', '?')} (Payload={hp.get('payload_bytes', '-')} B)"),
        ("4", "127.0.0.1", "127.0.0.1", "WebSocket", str(wt.get("total_loopback_frame_bytes", "-")),
         f"WebSocket Text [FIN] [MASKED=True] — seq=#{wt.get('json', {}).get('seq', '?')} (Payload={wt.get('payload_bytes', '-')} B)"),
        ("5", "127.0.0.1", "127.0.0.1", "WebSocket", str(wc.get("total_loopback_frame_bytes", "-")),
         f"WS Text [FIN] [MASK=False] — Srv->Cli ACTUATOR_CMD ({wc.get('json', {}).get('source', 'DASHBOARD')})"),
        ("6", "127.0.0.1", "127.0.0.1", "WebSocket", str(wa.get("total_loopback_frame_bytes", "-")),
         f"WS Text [FIN] [MASK=True] — Cli->Srv ACK (pump_state={wa.get('json', {}).get('pump_state', 'ON')})"),
    ]

    col_x = [0.01, 0.06, 0.17, 0.28, 0.39, 0.47]
    y_start = 0.84
    row_h = 0.115
    for r_idx, row in enumerate(rows):
        y = y_start - r_idx * row_h
        bg = "#1e293b" if r_idx == 0 else ("#172554" if r_idx in (1, 2) else ("#14532d" if r_idx >= 4 else "#3b2f16"))
        ax_list.add_patch(plt.Rectangle((0.005, y - 0.085), 0.99, row_h - 0.01, facecolor=bg, edgecolor="#334155", linewidth=0.6))
        color = "#f8fafc" if r_idx == 0 else "#e2e8f0"
        weight = "bold" if r_idx == 0 else "normal"
        for c_idx, val in enumerate(row):
            ax_list.text(col_x[c_idx], y - 0.045, val, color=color, fontsize=8.8, fontweight=weight, va="center", family="monospace")

    # Bottom-left: Handshake & Frame Dissection Details
    ax_det = fig.add_subplot(gs[1, 0])
    ax_det.set_facecolor("#111827")
    ax_det.axis("off")
    detail_lines = [
        "RFC 6455 Handshake & Frame Dissection (Live Capture)",
        "----------------------------------------------------",
        f"Sec-WebSocket-Key   : {hs.get('sec_websocket_key', '-')}",
        f"Sec-WebSocket-Accept: {hs.get('sec_websocket_accept', '-')}",
        f"SHA-1 + GUID Match  : {hs.get('expected_accept_verified', False)}",
        "",
        f"HTTP POST Header    : {hp.get('http_header_bytes', '-')} B  | JSON Payload: {hp.get('payload_bytes', '-')} B",
        f"HTTP Total Loopback : {hp.get('total_loopback_frame_bytes', '-')} B (44 B Lo/IP/TCP + {hp.get('total_app_bytes', '-')} B)",
        "",
        f"WS C->S Header+Mask : {wt.get('ws_header_bytes', '-')} B (2 B hdr + 4 B key 0x{wt.get('mask_key_hex', '00000000')})",
        f"WS C->S Masked Bit  : {wt.get('masked', True)}  | JSON Payload: {wt.get('payload_bytes', '-')} B",
        f"WS C->S Total Frame : {wt.get('total_loopback_frame_bytes', '-')} B",
        f"WS S->C Masked Bit  : {wc.get('masked', False)} ({wc.get('ws_header_bytes', '-')} B hdr, tanpa masking key)",
        f"Catatan: tcp_segments POST = {hp.get('tcp_segments', '-')}; contoh POST terpecah: "
        f"{(analysis.get('example_split_http_post') or {}).get('wire_frame_lengths', '-')}",
    ]
    ax_det.text(
        0.02, 0.96, "\n".join(detail_lines),
        color="#e2e8f0", fontsize=8.8, va="top", family="monospace",
        bbox=dict(boxstyle="round,pad=0.5", facecolor="#1e293b", edgecolor="#334155")
    )

    # Bottom-right: Bar Chart Comparison
    ax_bar = fig.add_subplot(gs[1, 1])
    ax_bar.set_facecolor("#111827")
    categories = ["HTTP POST\n(Odd Seq)", "WebSocket Frame\n(Even Seq)"]
    payload_vals = [hp.get("payload_bytes", 0), wt.get("payload_bytes", 0)]
    app_ovh_vals = [hp.get("http_header_bytes", 0), wt.get("ws_header_bytes", 0)]
    net_ovh_vals = [44, 44]

    x = [0, 1]
    ax_bar.bar(x, payload_vals, width=0.45, label="JSON Payload (B)", color="#22c55e")
    ax_bar.bar(x, app_ovh_vals, width=0.45, bottom=payload_vals, label="App Header/Mask Overhead (B)", color="#f59e0b")
    bottoms = [p + a for p, a in zip(payload_vals, app_ovh_vals)]
    ax_bar.bar(x, net_ovh_vals, width=0.45, bottom=bottoms, label="Loopback+IPv4+TCP (44 B)", color="#38bdf8")

    for i in range(2):
        tot = payload_vals[i] + app_ovh_vals[i] + net_ovh_vals[i]
        eta = (payload_vals[i] / tot * 100.0) if tot else 0.0
        ax_bar.text(x[i], tot + 6, f"Total: {tot} B\n(eff={eta:.1f}%)", ha="center", va="bottom", color="#f8fafc", fontsize=9, fontweight="bold")

    ax_bar.set_xticks(x)
    ax_bar.set_xticklabels(categories, color="#f8fafc", fontsize=9.5)
    ax_bar.set_ylabel("Bytes per Packet", color="#cbd5e1")
    ax_bar.set_ylim(0, max(bottoms[0] + 135, 420))
    ax_bar.set_title("Perbandingan Overhead Frame: HTTP POST vs WebSocket", color="#f8fafc", fontsize=10.5, fontweight="bold", pad=12)
    ax_bar.tick_params(colors="#cbd5e1")
    ax_bar.spines["top"].set_visible(False)
    ax_bar.spines["right"].set_visible(False)
    ax_bar.spines["left"].set_color("#475569")
    ax_bar.spines["bottom"].set_color("#475569")
    ax_bar.legend(facecolor="#1e293b", edgecolor="#334155", labelcolor="#f8fafc", fontsize=8.2, loc="upper right")

    fig.savefig(out_path, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)


def wait_for_server(url: str, timeout: float = 15.0) -> None:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        try:
            r = httpx.get(url, timeout=1.0)
            if r.status_code == 200:
                return
        except Exception:
            pass
        time.sleep(0.25)
    raise RuntimeError(f"Server di {url} tidak merespons dalam {timeout} detik.")


def launch_browser(p: Any):
    for kwargs in (
        {"headless": True},
        {"headless": True, "channel": "msedge"},
        {"headless": True, "channel": "chrome"},
    ):
        try:
            return p.chromium.launch(**kwargs), kwargs.get("channel", "chromium")
        except Exception:
            continue
    raise RuntimeError("Tidak ada browser Playwright/Edge/Chrome yang tersedia.")


def load_segments_from_pcap(pcap_path: Path, server_port: int = 8000) -> list[TcpSegmentRecord]:
    """Baca ulang .pcap LINKTYPE_NULL hasil tap menjadi daftar segmen TCP berisi payload."""
    data = pcap_path.read_bytes()
    off = 24
    conn_ids: dict[int, int] = {}
    segments: list[TcpSegmentRecord] = []
    while off + 16 <= len(data):
        ts_sec, ts_usec, incl, _orig = struct.unpack("<IIII", data[off : off + 16])
        off += 16
        frame = data[off : off + incl]
        off += incl
        ihl = (frame[4] & 0x0F) * 4
        tcp = frame[4 + ihl :]
        src_port, dst_port = struct.unpack("!HH", tcp[:4])
        tcp_hlen = (tcp[12] >> 4) * 4
        payload = tcp[tcp_hlen:]
        client_port = src_port if dst_port == server_port else dst_port
        if client_port not in conn_ids:
            conn_ids[client_port] = len(conn_ids) + 1
        if not payload:
            continue
        segments.append(
            TcpSegmentRecord(
                timestamp=ts_sec + ts_usec / 1e6,
                conn_id=conn_ids[client_port],
                src_port=src_port,
                dst_port=dst_port,
                direction="C2S" if dst_port == server_port else "S2C",
                payload=payload,
            )
        )
    return segments


def reanalyze_existing_capture() -> None:
    pcap_path = CAPTURES_DIR / "lab03_loopback.pcap"
    results_path = CAPTURES_DIR / "verification_results.json"
    analysis = analyze_captured_traffic(load_segments_from_pcap(pcap_path))
    results = json.loads(results_path.read_text(encoding="utf-8")) if results_path.exists() else {}
    results["packet_analysis"] = analysis
    results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    render_wireshark_analysis_image(analysis, SCREENSHOTS_DIR / "06_wireshark_packet_analysis.png")
    hp = analysis["representative_http_post"] or {}
    sp = analysis.get("example_split_http_post") or {}
    print(
        f"[REANALYZE] POST rep seq={hp.get('json', {}).get('seq')} segs={hp.get('tcp_segments')} "
        f"frames={hp.get('wire_frame_lengths')} | split seq={sp.get('json', {}).get('seq')} "
        f"frames={sp.get('wire_frame_lengths')} | single={analysis['sim_http_post_single_segment']} "
        f"split={analysis['sim_http_post_split_segments']}"
    )


def main() -> None:
    if "--reanalyze" in sys.argv:
        reanalyze_existing_capture()
        return

    CAPTURES_DIR.mkdir(parents=True, exist_ok=True)
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)

    tap = TcpLoopbackTap(listen_host="127.0.0.1", listen_port=8000, target_port=8001)
    tap.start()

    uvicorn_proc = subprocess.Popen(
        [sys.executable, "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8001"],
        cwd=str(BACKEND_DIR),
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        text=True,
    )

    sim_proc: subprocess.Popen[str] | None = None
    results: dict[str, Any] = {}

    try:
        wait_for_server("http://127.0.0.1:8000/health", timeout=20.0)
        print("[VERIFY] Server FastAPI + TcpLoopbackTap aktif pada http://127.0.0.1:8000")

        with sync_playwright() as p:
            browser, browser_name = launch_browser(p)
            results["browser_used"] = browser_name
            context = browser.new_context(viewport={"width": 1440, "height": 960})

            # --- 1. Swagger UI: Uji 201 (valid) & 422 (invalid Pydantic) ---
            page_docs = context.new_page()
            page_docs.goto("http://127.0.0.1:8000/docs", wait_until="networkidle", timeout=30000)

            post_op = page_docs.locator("#operations-default-ingest_telemetry_http_api_v1_telemetry_post")
            post_op.locator(".opblock-summary-control").click()
            post_op.locator("button.try-out__btn").click()

            valid_json = json.dumps(
                {
                    "node_id": "esp32-bengkulu-01",
                    "seq": 1,
                    "temp_c": 29.5,
                    "hum_pct": 78.2,
                    "water_level_cm": 85.4,
                    "pump_state": "OFF",
                },
                indent=2,
            )
            textarea = post_op.locator("textarea.body-param__text")
            textarea.fill(valid_json)
            post_op.locator("button.execute").click()
            post_op.locator(".live-responses-table .response-col_status", has_text="201").wait_for(timeout=10000)
            resp_201_text = post_op.locator(".live-responses-table pre.microlight").first.inner_text()
            post_op.locator(".live-responses-table").scroll_into_view_if_needed()
            page_docs.screenshot(path=str(SCREENSHOTS_DIR / "01_swagger_201_valid.png"))
            results["swagger_201"] = {"status": 201, "response": json.loads(resp_201_text)}

            invalid_json = json.dumps(
                {
                    "node_id": "esp32-bengkulu-01",
                    "seq": 2,
                    "temp_c": -99.0,
                    "hum_pct": 78.2,
                    "water_level_cm": 85.4,
                    "pump_state": "OFF",
                },
                indent=2,
            )
            textarea.fill(invalid_json)
            post_op.locator("button.execute").click()
            post_op.locator(".live-responses-table .response-col_status", has_text="422").wait_for(timeout=10000)
            resp_422_text = post_op.locator(".live-responses-table pre.microlight").first.inner_text()
            post_op.locator(".live-responses-table").scroll_into_view_if_needed()
            page_docs.screenshot(path=str(SCREENSHOTS_DIR / "02_swagger_422_invalid.png"))
            results["swagger_422"] = {"status": 422, "response": json.loads(resp_422_text)}
            print("[VERIFY] Swagger UI 201 & 422 lulus.")

            # --- 2 & 3. Dashboard + Simulator + WS-PUSH + ACK ---
            page_dash = context.new_page()
            page_dash.goto("http://127.0.0.1:8000/", wait_until="domcontentloaded")
            page_dash.locator("#ws-status", has_text="TERHUBUNG").wait_for(timeout=10000)

            sim_proc = subprocess.Popen(
                [
                    sys.executable,
                    str(LAB_DIR / "simulated_esp32_client.py"),
                    "--host",
                    "127.0.0.1",
                    "--port",
                    "8000",
                    "--duration",
                    "16",
                    "--interval",
                    "0.9",
                ],
                cwd=str(LAB_DIR),
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
            )

            page_dash.locator("#device-status", has_text="ONLINE (WS)").wait_for(timeout=15000)
            page_dash.wait_for_function(
                "() => document.querySelectorAll('#telemetry-tbody tr').length >= 4",
                timeout=15000,
            )

            # Klik Nyalakan Pompa -> WS-PUSH + ACK instan
            page_dash.locator("#btn-pump-on").click()
            page_dash.locator("#ack-status", has_text="ACK Diterima!").wait_for(timeout=5000)
            page_dash.locator("#ack-status", has_text="ON").wait_for(timeout=5000)
            ack_on_text = page_dash.locator("#ack-status").inner_text()
            page_dash.screenshot(path=str(SCREENSHOTS_DIR / "03_dashboard_ws_push_on.png"))
            results["ws_push_on_ack_text"] = ack_on_text

            time.sleep(0.8)
            page_dash.locator("#btn-pump-off").click()
            page_dash.locator("#ack-status", has_text="Pompa OFF").wait_for(timeout=5000)
            ack_off_text = page_dash.locator("#ack-status").inner_text()
            results["ws_push_off_ack_text"] = ack_off_text
            print(f"[VERIFY] WS-PUSH ON & OFF ACK lulus: {ack_on_text}")

            # --- 4. C6 Auto-Flood Guard & GET /api/v1/stats ---
            flood_resp = httpx.post(
                "http://127.0.0.1:8000/api/v1/telemetry",
                json={
                    "node_id": "esp32-bengkulu-01",
                    "seq": 99,
                    "temp_c": 30.1,
                    "hum_pct": 84.0,
                    "water_level_cm": 165.5,
                    "pump_state": "OFF",
                },
                timeout=5.0,
            )
            assert flood_resp.status_code == 201
            flood_json = flood_resp.json()
            assert flood_json["alert"] is True
            assert flood_json["auto_flood_guard"] is True
            assert flood_json["desired_pump_state"] == "ON"

            page_dash.locator("#flood-banner.active").wait_for(timeout=5000)
            page_dash.locator("#ack-status", has_text="AUTO_FLOOD_GUARD").wait_for(timeout=5000)
            auto_flood_ack_text = page_dash.locator("#ack-status").inner_text()
            page_dash.screenshot(path=str(SCREENSHOTS_DIR / "04_c6_auto_flood_guard.png"))
            results["c6_auto_flood_guard"] = {
                "http_response": flood_json,
                "dashboard_ack_text": auto_flood_ack_text,
            }

            # Wait for simulator to finish naturally
            sim_stdout, _ = sim_proc.communicate(timeout=25)
            results["simulator_stdout_lines"] = sim_stdout.strip().splitlines()
            assert "[WS-PUSH]" in sim_stdout and "AUTO_FLOOD_GUARD" in sim_stdout

            # Test GET /api/v1/stats in Swagger UI
            stats_direct = httpx.get("http://127.0.0.1:8000/api/v1/stats", timeout=5.0).json()
            results["c6_stats_json"] = stats_direct

            stats_op = page_docs.locator("#operations-default-get_telemetry_stats_api_v1_stats_get")
            stats_op.locator(".opblock-summary-control").click()
            stats_op.locator("button.try-out__btn").click()
            stats_op.locator("button.execute").click()
            stats_op.locator(".live-responses-table .response-col_status", has_text="200").wait_for(timeout=10000)
            stats_op.scroll_into_view_if_needed()
            page_docs.screenshot(path=str(SCREENSHOTS_DIR / "05_c6_stats_swagger.png"))
            print("[VERIFY] C6 Auto-Flood Guard & GET /api/v1/stats lulus.")

            browser.close()

        # Fetch latest events for exact latency records
        latest_data = httpx.get("http://127.0.0.1:8000/api/v1/telemetry/latest", timeout=5.0).json()
        results["telemetry_count"] = latest_data["count"]
    finally:
        if sim_proc and sim_proc.poll() is None:
            sim_proc.terminate()
        tap.stop()
        uvicorn_proc.terminate()
        try:
            uvicorn_out, _ = uvicorn_proc.communicate(timeout=5)
        except Exception:
            uvicorn_proc.kill()
            uvicorn_out = ""

    results["server_log_excerpt"] = [
        line for line in uvicorn_out.splitlines() if "[WS-PUSH]" in line or "[WS-ACK]" in line
    ]

    # Write PCAP and analyze packets
    pcap_path = CAPTURES_DIR / "lab03_loopback.pcap"
    write_loopback_pcap(tap.segments, pcap_path)
    analysis = analyze_captured_traffic(tap.segments)
    results["packet_analysis"] = analysis
    results["pcap_path"] = str(pcap_path)
    results["pcap_size_bytes"] = pcap_path.stat().st_size

    render_wireshark_analysis_image(analysis, SCREENSHOTS_DIR / "06_wireshark_packet_analysis.png")

    results_path = CAPTURES_DIR / "verification_results.json"
    results_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"[DONE] Semua verifikasi lulus! Hasil tersimpan di {results_path}")


if __name__ == "__main__":
    main()
