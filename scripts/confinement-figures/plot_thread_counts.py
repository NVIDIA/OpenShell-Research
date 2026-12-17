#!/usr/bin/env python3
# SPDX-FileCopyrightText: Copyright (c) 2026 NVIDIA CORPORATION & AFFILIATES. All rights reserved.
# SPDX-License-Identifier: Apache-2.0

# /// script
# requires-python = ">=3.10"
# dependencies = ["vl-convert-python>=1.9"]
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

import vl_convert as vlc

# Pulse numbers start at 1 in the receiver's output. Both figures use this excerpt.
FILENAME_PULSES = range(35, 38)
PANEL_WIDTH, PANEL_HEIGHT = 732, 216
THUMB_WIDTH, THUMB_HEIGHT = 360, 225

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
    group = [pulses[n - 1] for n in FILENAME_PULSES]
    if [_clock(p.start) for p in group] != ["16:08:41", "16:08:48", "16:08:54"]:
        raise ValueError("The selected pulses do not match the recorded filename excerpt")

    panels = []
    for selected, interval, title in [
        (group, 4, "A. Three successive pulses"),
        (group[:1], 2, "B. How the receiver measured the first pulse"),
    ]:
        start, end = selected[0].start - 2.2, selected[-1].end + 2.2
        points = [{"x": t, "y": v} for t, v in samples if start <= t <= end]
        ticks = range(math.ceil(start / interval) * interval, math.ceil(end), interval)
        marks = [_mark("line", "points", x="x", y="y", stroke=pal["signal"], strokeWidth=2)]
        if len(selected) > 1:
            _waveform_thumbnail(points, pal, thumbnail)
            for p in selected:
                label = f"{p.height:,.1f}".removesuffix(".0")
                marks.append(_label((p.start + p.end) / 2, p.top + 150, label, pal["ok"]))
        else:
            marks.extend(_pulse_detail(selected[0], pal))
        for p in selected:
            marks.extend([
                _mark("rule", x=p.start, x2=p.end, y=p.top, stroke=pal["ok"], strokeWidth=3),
                _mark("rule", x=p.start - 1.8, x2=p.end + 1.8, y=p.baseline,
                      stroke=pal["drift"], strokeWidth=2.5, strokeDash=[10, 4]),
            ])
        panels.append(_panel(
            title, points, marks,
            x_domain=(start, end), x_title="Time (UTC)", x_ticks=list(ticks),
            y_domain=(3000, 5320), y_title="Thread count", y_ticks=[3000, 3500, 4000, 4500, 5000],
            time_axis=True,
        ))
    _save_panels(path, pal, panels)


def plot_fit(fits: list[Fit], count: int, residuals: list[float], pal: dict, path: Path) -> None:
    """Plot the search and the signed distances printed by the receiver."""
    best = min(fits, key=lambda fit: fit.squared_error)
    error = best.rms(count)
    offset = f"{best.offset:g}".replace("-", "−")
    search = _panel(
        "A. Lowest RMS error at each step size",
        [{"x": f.step, "y": f.rms(count)} for f in fits],
        [
            _mark("rect", x=12, x2=fits[0].step, y=0.13, y2=0.325, fill=pal["muted"], opacity=0.1),
            _label((12 + fits[0].step) / 2, 0.21, "No valid", pal["muted"], bold=False),
            _label((12 + fits[0].step) / 2, 0.194, "offset", pal["muted"], bold=False),
            _mark("line", "points", x="x", y="y", stroke=pal["signal"], strokeWidth=2),
            _mark("symbol", x=best.step, y=error, size=105, fill=pal["ok"]),
            _mark("rule", x=best.step, y=error, x2=15.41, y2=0.163, stroke=pal["ok"], strokeWidth=1.5),
            _label(15.45, 0.196, f"{best.step:g} threads per step", pal["ok"], align="left"),
            _label(15.45, 0.18, f"Offset  {offset} threads", pal["ok"], align="left"),
            _label(15.45, 0.164, f"RMS error  {error:.3f} steps", pal["ok"], align="left"),
        ],
        x_domain=(12, 18), x_title="Threads per step", x_ticks=list(range(12, 19)),
        y_domain=(0.13, 0.325), y_title="RMS error (steps)",
        y_ticks=[n / 1000 for n in range(150, 325, 25)], y_format=".3f",
    )

    left, middle, right = FILENAME_PULSES
    selected = [{"x": n, "y": residuals[n - 1]} for n in FILENAME_PULSES]
    tip = max(point["y"] for point in selected) + 0.055
    rounding = _panel(
        "B. Signed rounding errors at the best fit",
        [{"x": n, "y": r} for n, r in enumerate(residuals, 1)],
        [
            _mark("rect", x=left - 0.5, x2=right + 0.5, y=-0.52, y2=0.52,
                  fill=pal["drift"], opacity=0.12),
            _mark("rule", x=0, x2=len(residuals) + 1, y=0, stroke=pal["muted"]),
            _mark("rule", "points", x="x", y="y", y2=0, stroke=pal["signal"], strokeWidth=1.5),
            _mark("symbol", "points", x="x", y="y", size=38, fill=pal["signal"]),
            _mark("rule", "selected", x="x", y="y", y2=0, stroke=pal["drift"], strokeWidth=2.2),
            _mark("symbol", "selected", x="x", y="y", shape="diamond", size=125,
                  fill=pal["drift"], stroke=pal["bg"]),
            _label(middle, 0.43, f"Pulses {left}–{right}", pal["drift"]),
            _mark("rule", x=middle, y=0.37, y2=tip, stroke=pal["drift"], strokeWidth=1.8),
            _mark("symbol", x=middle, y=tip, shape="triangle-down", fill=pal["drift"]),
        ],
        x_domain=(0, len(residuals) + 1), x_title="Pulse number in the receiver’s output",
        x_ticks=list(range(0, len(residuals) + 1, 20)),
        y_domain=(-0.52, 0.52), y_title="Signed error (steps)",
        y_ticks=[-0.5, -0.25, 0, 0.25, 0.5], y_format=".2f",
    )
    rounding["data"].append({"name": "selected", "values": selected})
    _save_panels(path, pal, [search, rounding])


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


def _mark(kind: str, data: str | None = None, **attributes) -> dict:
    """Encode Vega positions in data units, using field names for a series."""
    values = {}
    for key, value in attributes.items():
        if key in ("x", "y", "x2", "y2"):
            source = "field" if isinstance(value, str) else "value"
            values[key] = {"scale": key[0], source: value}
        else:
            values[key] = {"value": value}
    mark = {"type": kind, "encode": {"enter": values}}
    if data:
        mark["from"] = {"data": data}
    return mark


def _label(x: float, y: float, text: str, color: str, *, align="center", bold=True) -> dict:
    return _mark("text", x=x, y=y, text=text, fill=color, align=align, baseline="middle",
                 fontSize=15, fontWeight="bold" if bold else "normal")


def _pulse_detail(p: Pulse, pal: dict) -> list[dict]:
    marks = [_mark("symbol", "points", x="x", y="y", size=22, fill=pal["signal"])]
    for left, right in [(p.start - 1.8, p.start - 0.2), (p.end + 0.2, p.end + 1.8)]:
        marks.extend([
            _mark("rect", x=left, x2=right, y=3000, y2=5320, fill=pal["drift"], opacity=0.12),
            _label((left + right) / 2, 4150, "Gap", pal["drift"], bold=False),
        ])
    mid = (p.start + p.end) / 2
    x = p.start + 0.55
    low, high = p.baseline + 100, p.top - 100
    return marks + [
        _label(mid, p.top + 150, f"Top  {p.top:,.0f}", pal["ok"]),
        _label(mid, p.baseline - 120, f"Baseline  {p.baseline:,.0f}", pal["drift"]),
        _mark("rule", x=x, y=low, y2=high, stroke=pal["signal"], strokeWidth=2),
        _mark("symbol", x=x, y=low, shape="triangle-down", fill=pal["signal"]),
        _mark("symbol", x=x, y=high, shape="triangle-up", fill=pal["signal"]),
        _label(x + 0.15, 4150, f"Rise of {p.height:,.0f} threads", pal["signal"], align="left"),
    ]


def _scales(x_domain, y_domain, width: int, height: int) -> list[dict]:
    return [
        {"name": "x", "domain": x_domain, "range": [0, width], "zero": False},
        {"name": "y", "domain": y_domain, "range": [height, 0], "zero": False},
    ]


def _panel(
    title: str, points: list[dict], marks: list[dict], *,
    x_domain: tuple[float, float], x_title: str, x_ticks: list[int],
    y_domain: tuple[float, float], y_title: str, y_ticks: list[float],
    time_axis: bool = False, y_format: str = "d",
) -> dict:
    bottom = {"orient": "bottom", "scale": "x", "title": x_title, "values": x_ticks}
    if time_axis:
        bottom["encode"] = {"labels": {"update": {"text": {
            "signal": "utcFormat(datum.value * 1000, '%H:%M:%S')"
        }}}}
    return {
        "type": "group",
        "title": {"text": title, "anchor": "start", "offset": 12, "frame": "group"},
        "data": [{"name": "points", "values": points}],
        "scales": _scales(x_domain, y_domain, PANEL_WIDTH, PANEL_HEIGHT),
        "axes": [
            bottom,
            {"orient": "left", "scale": "y", "title": y_title, "values": y_ticks,
             "grid": True, "format": y_format},
        ],
        "marks": marks,
    }


def _save_panels(path: Path, pal: dict, panels: list[dict]) -> None:
    for panel, top in zip(panels, (50, 394), strict=True):
        panel["encode"] = {"enter": {
            "x": {"value": 90}, "y": {"value": top},
            "width": {"value": PANEL_WIDTH}, "height": {"value": PANEL_HEIGHT},
        }}
    spec = {
        "width": 864, "height": 672, "background": pal["bg"], "autosize": "none",
        "config": {
            "title": {"fontSize": 18, "color": pal["ink"]},
            "axis": {
                "domainColor": pal["rule"], "gridColor": pal["grid"], "tickColor": pal["muted"],
                "labelColor": pal["muted"], "labelFontSize": 13, "labelPadding": 4,
                "titleColor": pal["ink"], "titleFontSize": 15, "titleFontWeight": "normal",
                "titlePadding": 7, "tickSize": 4,
            },
        },
        "marks": panels,
    }
    path.write_bytes(vlc.vega_to_png(spec, scale=2.5))


def _waveform_thumbnail(points: list[dict], pal: dict, path: Path) -> None:
    """Draw the recorded trace on a scope grid without shrinking the figure labels."""
    start, end = points[0]["x"], points[-1]["x"]
    marks = []
    for i in range(1, 16):
        marks.append(_mark("rule", x=start + i * (end - start) / 16, y=2400, y2=5800,
                           stroke=pal["trace"], opacity=0.2 if i % 4 == 0 else 0.08))
    for i in range(1, 10):
        marks.append(_mark("rule", x=start, x2=end, y=2400 + i * 340,
                           stroke=pal["trace"], opacity=0.2 if i == 5 else 0.08))
    for width, opacity in [(18, 0.04), (10, 0.1), (3.6, 1)]:
        marks.append(_mark("line", "points", x="x", y="y", stroke=pal["trace"],
                           strokeJoin="round", strokeWidth=width, opacity=opacity))
    spec = {
        "width": THUMB_WIDTH, "height": THUMB_HEIGHT, "background": pal["scope"], "autosize": "none",
        "data": [{"name": "points", "values": points}],
        "scales": _scales((start, end), (2400, 5800), THUMB_WIDTH, THUMB_HEIGHT),
        "marks": marks,
    }
    path.write_bytes(vlc.vega_to_png(spec, scale=2))


if __name__ == "__main__":
    main()
