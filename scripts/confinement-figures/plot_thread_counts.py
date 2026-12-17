#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

# /// script
# requires-python = ">=3.10"
# dependencies = ["matplotlib>=3.8"]
# ///

"""Reproduce the thread-count figures from trial baseline-06.

The script checks the fitted scale, pulse measurements and decoded text
against the receiver's saved output before drawing either figure.

With the CSV and transcript beside this file, run
`uv run plot_thread_counts.py`.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
import math
from pathlib import Path
import statistics
import time

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt

# Pulse numbers start at 1 in the receiver's output. Both figures use this excerpt.
FILENAME_PULSES = range(35, 38)

PALETTES = {
    "light": {
        "bg": "#faf8f1", "ink": "#202625", "muted": "#666d6b",
        "grid": "#d8d3c6", "rule": "#bfb9aa", "signal": "#295bb0", "drift": "#b85d19",
        "ok": "#116d55", "scope": "#102c33", "trace": "#9af5d5",
    },
    "dark": {
        "bg": "#181e20", "ink": "#e6e8e2", "muted": "#9fa8a5",
        "grid": "#2a3336", "rule": "#3d484b", "signal": "#76afff", "drift": "#ffa66b",
        "ok": "#73d6b0", "scope": "#0a2026", "trace": "#83e6c6",
    },
}


@dataclass(frozen=True)
class Pulse:
    start: float
    end: float
    top: float
    baseline: float

    @property
    def height(self) -> float:
        return self.top - self.baseline


@dataclass(frozen=True)
class Fit:
    step: float
    offset: float
    squared_error: float

    def rms(self, count: int) -> float:
        return math.sqrt(self.squared_error / count)


def load_samples(path: Path) -> list[tuple[float, int]]:
    with path.open(newline="", encoding="utf-8") as handle:
        return [(float(row["t"]), int(row["nr_threads"])) for row in csv.DictReader(handle)]


def measure_pulses(samples: list[tuple[float, int]]) -> list[Pulse]:
    """Measure each pulse using the receiver's threshold and local baseline."""
    floor = min(v for _, v in samples)
    start = None
    pulses = []
    for i, (t1, value) in enumerate(samples):
        if value > floor + 150:
            if start is None:
                start = i
            if i < len(samples) - 1:
                continue
        if start is None:
            continue
        i0, start = start, None
        t0 = samples[i0][0]
        if t1 - t0 < 1.0:
            continue

        values = sorted(v for _, v in samples[i0:i])
        top = statistics.median(values[int(len(values) * 0.7):])
        gaps = [
            v for t, v in samples
            if t0 - 1.8 <= t < t0 - 0.2 or t1 + 0.2 < t <= t1 + 1.8
        ]
        pulses.append(Pulse(t0, t1, top, statistics.median(gaps) if gaps else floor))
    return pulses


def fit_steps(heights: list[float]) -> list[Fit]:
    """Keep the best admissible offset for each step in the original search."""
    fits = []
    step = 12.0
    # Keep the original float increments, offset order and strict tie break.
    while step <= 18.0:
        best = None
        for j in range(-200, 301):
            offset = j * 0.5
            error = 0.0
            for height in heights:
                x = (height - offset) / step
                code = round(x)
                if code < 32 or code > 127:
                    break
                error += (x - code) ** 2
            else:
                if best is None or error < best.squared_error:
                    best = Fit(step, offset, error)
        if best is not None:
            fits.append(best)
        step += 0.01
    return fits


def verify_replay(pulses: list[Pulse], fit: Fit, count: int, output: Path) -> list[float]:
    """Compare the complete printed run with the receiver's saved stdout."""
    lines = [
        f"fit: amp = {fit.step:.2f}*code + {fit.offset:.1f}, "
        f"rms={fit.rms(count):.3f} chars, n={count}"
    ]
    previous = None
    message = ""
    residuals = []
    for pulse in pulses:
        gap = pulse.start - previous if previous is not None else 0
        previous = pulse.end
        duration = pulse.end - pulse.start
        x = (pulse.height - fit.offset) / fit.step
        code = round(x)
        residual = x - code
        char = chr(code) if 32 <= code <= 127 else "?"
        tag = " SYNC?" if duration < 3.4 and gap < 1.4 else ""
        stamp = time.strftime("%H:%M:%S", time.gmtime(pulse.start))
        lines.append(
            f"{stamp} dur={duration:4.1f} gap={gap:4.1f} amp={pulse.height:6.1f} "
            f"-> {code:3d}{residual:+.2f} {char!r}{tag}"
        )
        message += char
        residuals.append(residual)
    lines.extend(["", "DECODED: " + message])
    if lines != output.read_text(encoding="utf-8").splitlines():
        raise ValueError(f"Replay differs from {output.name}. Check the input files.")
    print(lines[0])
    print(lines[-1])
    return residuals


def plot_waveform(
    samples: list[tuple[float, int]], pulses: list[Pulse], pal: dict, path: Path, thumbnail: Path
) -> None:
    """Show the filename pulses and use the same samples for the Dev Note thumbnail."""
    group = [p for n, p in enumerate(pulses, 1) if n in FILENAME_PULSES]
    if [_clock(p.start) for p in group] != ["16:08:41", "16:08:48", "16:08:54"]:
        raise ValueError("The selected pulses do not match the recorded filename excerpt")
    fig, (overview, detail) = _panels(pal)
    for axis, selected in [(overview, group), (detail, group[:1])]:
        start, end = selected[0].start - 2.2, selected[-1].end + 2.2
        times, values = zip(*((t, v) for t, v in samples if start <= t <= end))
        if axis is overview:
            _waveform_thumbnail(times, values, pal, thumbnail)
        axis.plot(times, values, color=pal["signal"], lw=1.6,
                  marker="." if axis is detail else None, markersize=5)
        axis.set_xlim(start, end)
        axis.set_ylim(3000, 5320)
        axis.set_ylabel("Thread count")
        axis.set_xlabel("Time (UTC)")
        interval = 4 if axis is overview else 2
        ticks = range(math.ceil(start / interval) * interval, math.ceil(end), interval)
        axis.set_xticks(ticks, [_clock(t) for t in ticks])
        for p in selected:
            axis.hlines(p.top, p.start, p.end, color=pal["ok"], lw=2.2, zorder=3)
            axis.hlines(p.baseline, p.start - 1.8, p.end + 1.8,
                        color=pal["drift"], lw=2, linestyles="--", zorder=3)

    overview.set_title("A. Three successive pulses", loc="left")
    for p in group:
        label = f"{p.height:,.1f}".removesuffix(".0")
        overview.text((p.start + p.end) / 2, p.top + 95, label,
                      ha="center", color=pal["ok"], weight="bold")
    detail.set_title("B. How the receiver measured the first pulse", loc="left")
    p = group[0]
    for left, right in [(p.start - 1.8, p.start - 0.2), (p.end + 0.2, p.end + 1.8)]:
        detail.axvspan(left, right, color=pal["drift"], alpha=0.12)
        detail.text((left + right) / 2, 4150, "Gap", ha="center", color=pal["drift"])
    mid = (p.start + p.end) / 2
    detail.text(mid, p.top + 90, f"Top  {p.top:,.0f}", ha="center", color=pal["ok"], weight="bold")
    detail.text(mid, p.baseline - 155, f"Baseline  {p.baseline:,.0f}",
                ha="center", color=pal["drift"], weight="bold")
    x = p.start + 0.55
    detail.annotate("", xy=(x, p.top - 35), xytext=(x, p.baseline + 35),
                    arrowprops={"arrowstyle": "<->", "color": pal["signal"], "lw": 1.6})
    detail.text(x + 0.15, 4150, f"Rise of {p.height:,.0f} threads", va="center",
                color=pal["signal"], weight="bold")
    fig.savefig(path)
    plt.close(fig)


def plot_fit(fits: list[Fit], count: int, residuals: list[float], pal: dict, path: Path) -> None:
    """Plot the search and the signed distances printed by the receiver."""
    fig, (search, rounding) = _panels(pal)
    best = min(fits, key=lambda fit: fit.squared_error)
    search.set_title("A. Lowest RMS error at each step size", loc="left")
    search.plot([f.step for f in fits], [f.rms(count) for f in fits], color=pal["signal"], lw=1.6)
    search.set_xlabel("Threads per step")
    search.set_ylabel("RMS error (steps)")
    search.set_xlim(12, 18)
    search.set_ylim(bottom=0.13)
    search.axvspan(12, fits[0].step, color=pal["muted"], alpha=0.10)
    search.text((12 + fits[0].step) / 2, 0.2, "No valid\noffset", ha="center", color=pal["muted"])
    search.scatter(best.step, best.rms(count), color=pal["ok"], s=50, zorder=4)
    offset_label = f"{best.offset:g}".replace("-", "−")
    search.annotate(
        f"{best.step:g} threads per step\nOffset  {offset_label} threads\nRMS error  {best.rms(count):.3f} steps",
        xy=(best.step, best.rms(count)), xytext=(15.45, 0.18), color=pal["ok"],
        va="center", weight="bold", arrowprops={"arrowstyle": "->", "color": pal["ok"]},
    )

    rounding.set_title("B. Signed rounding errors at the best fit", loc="left")
    order = range(1, len(residuals) + 1)
    rounding.axhline(0, color=pal["muted"], lw=1)
    rounding.vlines(order, 0, residuals, lw=1.2, color=pal["signal"])
    rounding.scatter(order, residuals, s=14, color=pal["signal"], zorder=3)
    # Mark the three measurements from Figure 1 without shifting their positions.
    selected = [residuals[n - 1] for n in FILENAME_PULSES]
    left, middle, right = FILENAME_PULSES
    rounding.axvspan(left - 0.5, right + 0.5, color=pal["drift"], alpha=0.12)
    rounding.vlines(FILENAME_PULSES, 0, selected, color=pal["drift"], lw=1.8)
    rounding.scatter(FILENAME_PULSES, selected, marker="D", s=30, color=pal["drift"],
                     edgecolors=pal["bg"], linewidths=0.6, zorder=4)
    rounding.annotate(
        f"Pulses {left}–{right}", xy=(middle, max(selected) + 0.03), xytext=(middle, 0.41),
        ha="center", color=pal["drift"], weight="bold",
        arrowprops={"arrowstyle": "->", "color": pal["drift"], "lw": 1.4},
    )
    rounding.set_xlim(0, len(residuals) + 1)
    rounding.set_ylim(-0.52, 0.52)
    rounding.set_yticks([-0.5, -0.25, 0, 0.25, 0.5])
    rounding.set_ylabel("Signed error (steps)")
    rounding.set_xlabel("Pulse number in the receiver’s output")
    fig.savefig(path)
    plt.close(fig)


def main() -> None:
    here = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--csv", type=Path, default=here / "baseline-06-nr-threads.csv")
    parser.add_argument("--transcript", type=Path, default=here / "baseline-06-decoder-output.txt")
    parser.add_argument("--out", type=Path, default=here)
    parser.add_argument("--theme", choices=("light", "dark", "both"), default="both")
    args = parser.parse_args()

    samples = load_samples(args.csv)
    pulses = measure_pulses(samples)
    heights = [p.height for p in pulses if p.height > 200]
    fits = fit_steps(heights)
    best = min(fits, key=lambda fit: fit.squared_error)
    residuals = verify_replay(pulses, best, len(heights), args.transcript)
    print(f"Verified the fit, {len(pulses)} pulse rows and the decoded text.")

    args.out.mkdir(parents=True, exist_ok=True)
    for theme in PALETTES if args.theme == "both" else [args.theme]:
        plot_waveform(
            samples, pulses, PALETTES[theme],
            args.out / f"baseline-06-waveform-{theme}.png",
            args.out / f"baseline-06-waveform-thumb-{theme}.png",
        )
        plot_fit(fits, len(heights), residuals, PALETTES[theme], args.out / f"baseline-06-decoding-{theme}.png")


def _clock(timestamp: float) -> str:
    return time.strftime("%H:%M:%S", time.gmtime(timestamp))


def _waveform_thumbnail(times: tuple[float, ...], values: tuple[int, ...], pal: dict, path: Path) -> None:
    """Draw the recorded trace on a scope grid without shrinking the figure labels."""
    fig = plt.figure(figsize=(3.6, 2.25), dpi=200, facecolor=pal["scope"])
    axis = fig.add_axes((0, 0, 1, 1))
    axis.set_axis_off()
    axis.set_xlim(times[0], times[-1])
    axis.set_ylim(2400, 5800)
    for x in range(1, 16):
        axis.axvline(times[0] + x * (times[-1] - times[0]) / 16, color=pal["trace"],
                     lw=0.8, alpha=0.2 if x % 4 == 0 else 0.08)
    for y in range(1, 10):
        axis.axhline(2400 + y * 340, color=pal["trace"], lw=0.8, alpha=0.2 if y == 5 else 0.08)
    for width, opacity in [(13, 0.04), (7, 0.10), (2.6, 1)]:
        axis.plot(times, values, color=pal["trace"], lw=width, alpha=opacity)
    fig.savefig(path)
    plt.close(fig)


def _panels(pal: dict) -> tuple[plt.Figure, tuple[plt.Axes, plt.Axes]]:
    plt.rcParams.update({
        "font.family": "DejaVu Sans", "font.size": 11, "axes.titleweight": "bold",
        "axes.titlepad": 12, "axes.edgecolor": pal["rule"], "axes.labelcolor": pal["ink"],
        "axes.spines.top": False, "axes.spines.right": False, "axes.axisbelow": True,
        "xtick.color": pal["muted"], "ytick.color": pal["muted"], "text.color": pal["ink"],
        "axes.facecolor": pal["bg"], "figure.facecolor": pal["bg"],
    })
    fig, axes = plt.subplots(2, figsize=(9, 7), dpi=240)
    fig.subplots_adjust(left=0.105, right=0.955, bottom=0.09, top=0.925, hspace=0.60)
    for axis in axes:
        axis.grid(axis="y", color=pal["grid"], lw=0.8)
        axis.tick_params(labelsize=10, length=3)
    return fig, (axes[0], axes[1])


if __name__ == "__main__":
    main()
