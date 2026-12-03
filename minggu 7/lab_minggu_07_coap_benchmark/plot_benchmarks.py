"""
Lab-5 Minggu 7 — Pembuat Grafik Benchmarking (Soal C3)
Menghasilkan dua grafik batang terpisah dari benchmark_results.csv:
  1. Grafik (a): Perbandingan P50 vs P95 RTT (ms) pada Skenario A, B, dan C
  2. Grafik (b): Perbandingan Delivery Ratio (%) pada Skenario A, B, dan C
"""

from __future__ import annotations

import argparse
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd


SCENARIO_TITLES = {
    "A_baseline_0loss_0ms": "Skenario A: Baseline\n(Delay 0 ms, Loss 0%)",
    "B_cellular_5loss_100ms": "Skenario B: Seluler Menengah\n(Delay 100±20 ms, Loss 5%)",
    "C_poor_15loss_200ms": "Skenario C: Sinyal Buruk\n(Delay 200±50 ms, Loss 15%)",
}

PROTOCOL_ORDER = [
    "HTTP POST (Close)",
    "HTTP POST (Keep-Alive)",
    "MQTT QoS 0",
    "MQTT QoS 1",
    "CoAP CON",
    "CoAP NON",
]

SHORT_LABELS = [
    "HTTP\n(Close)",
    "HTTP\n(Keep-Alive)",
    "MQTT\nQoS 0",
    "MQTT\nQoS 1",
    "CoAP\nCON",
    "CoAP\nNON",
]


def plot_rtt_p50_vs_p95(df: pd.DataFrame, out_path: Path) -> None:
    scenarios = [s for s in SCENARIO_TITLES if s in set(df["label"])]
    if not scenarios:
        scenarios = list(df["label"].unique())

    fig, axes = plt.subplots(1, len(scenarios), figsize=(16, 5.8), sharey=False)
    if len(scenarios) == 1:
        axes = [axes]

    x = np.arange(len(PROTOCOL_ORDER))
    width = 0.37

    for ax, scen in zip(axes, scenarios):
        sub = df[df["label"] == scen].set_index("protocol").reindex(PROTOCOL_ORDER)
        p50 = sub["p50_ms"].fillna(0.0).to_numpy()
        p95 = sub["p95_ms"].fillna(0.0).to_numpy()

        bars_p50 = ax.bar(
            x - width / 2,
            p50,
            width,
            label="P50 RTT (Median)",
            color="#1f77b4",
            edgecolor="#103d5d",
            linewidth=0.8,
        )
        bars_p95 = ax.bar(
            x + width / 2,
            p95,
            width,
            label="P95 RTT (Tail Latency)",
            color="#ff7f0e",
            edgecolor="#7f3f05",
            linewidth=0.8,
        )

        ax.set_title(SCENARIO_TITLES.get(scen, scen), fontsize=11, fontweight="bold", pad=10)
        ax.set_xticks(x)
        ax.set_xticklabels(SHORT_LABELS, fontsize=8.8)
        ax.set_ylabel("Round-Trip Time / Latensi (ms)", fontsize=10)
        ax.grid(axis="y", linestyle="--", alpha=0.45)
        ax.set_axisbelow(True)

        ymax = max(float(np.max(p95)) if len(p95) else 1.0, 10.0)
        ax.set_ylim(0, ymax * 1.22)

        for bar in bars_p50:
            h = bar.get_height()
            ax.annotate(
                f"{h:.0f}" if h >= 20 else f"{h:.1f}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.3,
                color="#103d5d",
                fontweight="bold",
            )
        for bar in bars_p95:
            h = bar.get_height()
            ax.annotate(
                f"{h:.0f}" if h >= 20 else f"{h:.1f}",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=7.3,
                color="#8c3b00",
                fontweight="bold",
            )

        if scen == "C_poor_15loss_200ms":
            ax.axhline(2000, color="#d62728", linestyle=":", linewidth=1.2, label="Ambang 2.000 ms (RTO)")
            ax.legend(loc="upper left", fontsize=8.2, framealpha=0.92)
        else:
            ax.legend(loc="upper right", fontsize=8.2, framealpha=0.92)

    fig.suptitle(
        "Komparasi Latensi P50 vs P95 RTT Tiga Protokol IoT (N = 30 Sampel, Payload = 60 Byte)",
        fontsize=13,
        fontweight="bold",
        y=0.99,
    )
    fig.tight_layout(rect=[0, 0, 1, 0.94])
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    print(f"[+] Grafik P50 vs P95 RTT disimpan ke: {out_path.resolve()}")


def plot_delivery_ratio(df: pd.DataFrame, out_path: Path) -> None:
    scenarios = [s for s in SCENARIO_TITLES if s in set(df["label"])]
    if not scenarios:
        scenarios = list(df["label"].unique())

    fig, ax = plt.subplots(figsize=(12.5, 5.8))
    x = np.arange(len(PROTOCOL_ORDER))
    total_width = 0.78
    width = total_width / max(len(scenarios), 1)
    palette = ["#2ca02c", "#17becf", "#d62728"]

    for idx, scen in enumerate(scenarios):
        sub = df[df["label"] == scen].set_index("protocol").reindex(PROTOCOL_ORDER)
        vals = sub["delivery_pct"].fillna(0.0).to_numpy()
        offset = (idx - (len(scenarios) - 1) / 2) * width
        short_scen = SCENARIO_TITLES.get(scen, scen).replace("\n", " ")
        bars = ax.bar(
            x + offset,
            vals,
            width * 0.92,
            label=short_scen,
            color=palette[idx % len(palette)],
            edgecolor="#222222",
            linewidth=0.75,
        )
        for bar in bars:
            h = bar.get_height()
            ax.annotate(
                f"{h:.1f}%",
                xy=(bar.get_x() + bar.get_width() / 2, h),
                xytext=(0, 3),
                textcoords="offset points",
                ha="center",
                va="bottom",
                fontsize=8.0,
                fontweight="bold",
            )

    ax.set_title(
        "Komparasi Rasio Keberhasilan Pengiriman (Delivery Ratio %) pada Skenario A, B, dan C",
        fontsize=12.5,
        fontweight="bold",
        pad=12,
    )
    ax.set_xticks(x)
    ax.set_xticklabels(PROTOCOL_ORDER, fontsize=9.5)
    ax.set_ylabel("Delivery Ratio / Sukses (%)", fontsize=10.5)
    ax.set_ylim(0, 116)
    ax.axhline(100.0, color="#555555", linestyle="--", linewidth=0.9, alpha=0.6)
    ax.grid(axis="y", linestyle="--", alpha=0.45)
    ax.set_axisbelow(True)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.11),
        ncol=3,
        fontsize=8.8,
        framealpha=0.95,
    )

    fig.tight_layout()
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_path, dpi=220)
    plt.close(fig)
    print(f"[+] Grafik Delivery Ratio (%) disimpan ke: {out_path.resolve()}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot hasil benchmark Lab-5 Minggu 7")
    parser.add_argument("--csv", default="benchmark_results.csv", help="Berkas CSV input")
    parser.add_argument("--outdir", default="figures", help="Direktori output PNG")
    args = parser.parse_args()

    csv_path = Path(args.csv)
    if not csv_path.exists():
        raise FileNotFoundError(f"Berkas CSV tidak ditemukan: {csv_path}")

    df = pd.read_csv(csv_path)
    out_dir = Path(args.outdir)
    plot_rtt_p50_vs_p95(df, out_dir / "grafik_c3a_p50_vs_p95_rtt.png")
    plot_delivery_ratio(df, out_dir / "grafik_c3b_delivery_ratio.png")


if __name__ == "__main__":
    main()
