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
    peak: int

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
        pulses.append(Pulse(t0, t1, top, statistics.median(gaps) if gaps else floor, values[-1]))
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
    """Show raw pulses with local baselines and before/after background subtraction."""
    group = [pulses[n - 1] for n in FILENAME_PULSES]
    if [_clock(p.start) for p in group] != ["16:08:41", "16:08:48", "16:08:54"]:
        raise ValueError("The selected pulses do not match the recorded filename excerpt")

    floor = min(v for _, v in samples)
    fixed_heights = [p.peak - floor for p in group]
    if fixed_heights != [1815, 1821, 1787]:
        raise ValueError("The fixed-baseline heights do not match the receiver's first pass")

    start, end = group[0].start - 2.2, group[-1].end + 2.2
    points = [{"x": t, "y": v} for t, v in samples if start <= t <= end]
    ticks = list(range(math.ceil(start / 4) * 4, math.ceil(end), 4))
    _waveform_thumbnail(points, pal, thumbnail)

    # Panel A: raw trace with shaded gap windows, local baselines, and plateau tops.
    raw_marks = []
    gap_windows = [
        (group[0].start - 1.8, group[0].start - 0.2),
        (group[0].end + 0.2, group[1].start - 0.2),
        (group[1].end + 0.2, group[2].start - 0.2),
        (group[2].end + 0.2, group[2].end + 1.8),
    ]
    for left, right in gap_windows:
        raw_marks.append(_mark("rect", x=left, x2=right, y=2900, y2=5380,
                               fill=pal["drift"], opacity=0.10))
    raw_marks.append(_label((gap_windows[0][0] + gap_windows[0][1]) / 2, 4150,
                            "Gap", pal["drift"], bold=False))
    raw_marks.append(_mark("line", "points", x="x", y="y", stroke=pal["signal"], strokeWidth=2))
    for i, (num, p) in enumerate(zip(FILENAME_PULSES, group, strict=True)):
        mid = (p.start + p.end) / 2
        top_text = f"Top {p.top:,.1f}".removesuffix(".0") if i == 0 else f"{p.top:,.1f}".removesuffix(".0")
        base_text = f"Baseline {p.baseline:,.0f}" if i == 0 else f"{p.baseline:,.0f}"
        raw_marks.extend([
            _mark("rule", x=p.start, x2=p.end, y=p.top, stroke=pal["ok"], strokeWidth=3),
            _mark("rule", x=p.start - 0.8, x2=p.end + 0.8, y=p.baseline,
                  stroke=pal["drift"], strokeWidth=2.5, strokeDash=[10, 4]),
            _label(mid, p.top + 185, top_text, pal["ok"]),
            _label(mid, p.baseline - 155, base_text, pal["drift"]),
            _label(mid, 4150, f"Pulse {num}", pal["muted"], bold=False),
        ])
    raw_panel = _panel(
        "A. Raw thread count with local baselines and plateau tops", points, raw_marks,
        x_domain=(start, end), x_title="Time (UTC)", x_ticks=ticks,
        y_domain=(2900, 5380), y_title="Thread count", y_ticks=[3000, 3500, 4000, 4500, 5000],
        time_axis=True,
    )

    # Panel B: pulse heights before (fixed baseline) vs. after (local background subtraction).
    mids = [(p.start + p.end) / 2 for p in group]
    before_pts = [{"x": x, "y": h} for x, h in zip(mids, fixed_heights, strict=True)]
    after_pts = [{"x": x, "y": p.height} for x, p in zip(mids, group, strict=True)]
    guide_y = (group[0].height + group[2].height) / 2
    comp_marks = [
        _mark("rule", x=group[0].start, x2=group[2].end, y=guide_y,
              stroke=pal["ok"], strokeWidth=1.4, strokeDash=[4, 4], opacity=0.45),
        _mark("line", "before", x="x", y="y", stroke=pal["drift"], strokeWidth=1.8, strokeDash=[6, 4]),
        _mark("line", "after", x="x", y="y", stroke=pal["ok"], strokeWidth=1.8, opacity=0.6),
    ]
    for i, (p, fh) in enumerate(zip(group, fixed_heights, strict=True)):
        mid = (p.start + p.end) / 2
        ah_text = f"{p.height:,.1f}".removesuffix(".0")
        after_label_y = p.height - 20 if i == 1 else p.height - 14
        comp_marks.extend([
            _mark("rule", x=p.start, x2=p.end, y=fh,
                  stroke=pal["drift"], strokeWidth=3, strokeDash=[8, 4]),
            _mark("symbol", x=mid, y=fh, size=85, fill=pal["bg"], stroke=pal["drift"], strokeWidth=2.5),
            _label(mid, fh + 14, f"{fh:,}", pal["drift"]),
            _mark("rule", x=p.start, x2=p.end, y=p.height, stroke=pal["ok"], strokeWidth=3.5),
            _mark("symbol", x=mid, y=p.height, size=85, fill=pal["ok"]),
            _label(mid, after_label_y, ah_text, pal["ok"]),
        ])

    # Compact inline legend in the open top-right area above pulse 37.
    lx = group[2].start - 1.4
    comp_marks.extend([
        _mark("rule", x=lx, x2=lx + 0.9, y=1853, stroke=pal["drift"], strokeWidth=3, strokeDash=[6, 3]),
        _label(lx + 1.15, 1853, "Before: peak − fixed baseline", pal["drift"], align="left"),
        _mark("rule", x=lx, x2=lx + 0.9, y=1836, stroke=pal["ok"], strokeWidth=3.5),
        _label(lx + 1.15, 1836, "After: plateau − local baseline", pal["ok"], align="left"),
    ])

    comp_panel = _panel(
        "B. Measured pulse heights before and after background subtraction", before_pts, comp_marks,
        x_domain=(start, end), x_title="Time (UTC)", x_ticks=ticks,
        y_domain=(1715, 1868), y_title="Pulse height (threads)",
        y_ticks=[1725, 1750, 1775, 1800, 1825, 1850],
        time_axis=True,
    )
    comp_panel["data"] = [
        {"name": "before", "values": before_pts},
        {"name": "after", "values": after_pts},
    ]
    _save_panels(path, pal, [raw_panel, comp_panel])


def plot_fit(pulses: list[Pulse], best: Fit, pal: dict, path: Path) -> None:
    """Plot all 107 measured pulse heights against ASCII codes with the fitted line."""
    panel_h = 280
    heights = [p.height for p in pulses if p.height > 200]
    offset_sign = "−" if best.offset < 0 else "+"
    offset_mag = f"{abs(best.offset):g}"

    pts = [{"x": round((h - best.offset) / best.step), "y": h} for h in heights]
    selected = [
        {"x": round((pulses[n - 1].height - best.offset) / best.step), "y": pulses[n - 1].height}
        for n in FILENAME_PULSES
    ]
    line_pts = [
        {"x": 32, "y": best.step * 32 + best.offset},
        {"x": 127, "y": best.step * 127 + best.offset},
    ]

    marks = []
    # Shaded ASCII character-class bands along the x-axis.
    bands = [
        (47.5, 57.5, "0–9", pal["signal"]),
        (64.5, 90.5, "A–Z", pal["signal"]),
        (96.5, 122.5, "a–z", pal["ok"]),
    ]
    for left, right, label, color in bands:
        marks.extend([
            _mark("rect", x=left, x2=right, y=350, y2=2020, fill=color, opacity=0.07),
            _label((left + right) / 2, 430, label, color, bold=False),
        ])

    # Fitted line and all 107 measured pulses.
    marks.extend([
        _mark("line", "fit", x="x", y="y", stroke=pal["ok"], strokeWidth=2.6),
        _mark("symbol", "points", x="x", y="y", size=48, fill=pal["signal"], opacity=0.72),
    ])

    # Slope callout triangle along the middle of the fitted line (+10 codes -> +150 threads).
    sx0, sx1 = 65, 75
    sy0 = best.step * sx0 + best.offset
    sy1 = best.step * sx1 + best.offset
    marks.extend([
        _mark("rule", x=sx0, x2=sx1, y=sy0, stroke=pal["ok"], strokeWidth=1.6, strokeDash=[4, 3]),
        _mark("rule", x=sx1, y=sy0, y2=sy1, stroke=pal["ok"], strokeWidth=1.6, strokeDash=[4, 3]),
        _label((sx0 + sx1) / 2, sy0 - 70, "+10 codes", pal["ok"], bold=False),
        _label(sx1 + 1.8, (sy0 + sy1) / 2, "+150 threads", pal["ok"], align="left", bold=False),
    ])

    # Lookup guides for pulses 35 & 37 (1,741 / 1,741.5 -> 122 'z') and pulse 36 (1,797 -> 126 '~').
    p35_x, p35_y = selected[0]["x"], selected[0]["y"]
    p36_x, p36_y = selected[1]["x"], selected[1]["y"]
    marks.extend([
        _mark("rule", x=30, x2=p35_x, y=p35_y, stroke=pal["drift"], strokeWidth=1.5, strokeDash=[5, 4], opacity=0.8),
        _mark("rule", x=p35_x, y=350, y2=p35_y, stroke=pal["drift"], strokeWidth=1.5, strokeDash=[5, 4], opacity=0.8),
        _mark("rule", x=30, x2=p36_x, y=p36_y, stroke=pal["drift"], strokeWidth=1.3, strokeDash=[5, 4], opacity=0.45),
        _mark("rule", x=p36_x, y=350, y2=p36_y, stroke=pal["drift"], strokeWidth=1.5, strokeDash=[5, 4], opacity=0.55),
        _mark("symbol", "selected", x="x", y="y", shape="diamond", size=145,
              fill=pal["drift"], stroke=pal["bg"], strokeWidth=1.5),
        # Clean non-overlapping callouts: Pulse 36 above-left, Pulses 35 & 37 in open space below the line.
        _label(p36_x, p36_y + 115, "Pulse 36: 1,797 → 126 (‘~’)", pal["drift"], align="right"),
        _mark("rule", x=p35_x - 3.5, y=1320, x2=p35_x - 0.6, y2=p35_y - 45,
              stroke=pal["drift"], strokeWidth=1.4, opacity=0.75),
        _label(p35_x - 4.2, 1290, "Pulses 35 & 37", pal["drift"], align="right"),
        _label(p35_x - 4.2, 1200, "1,741 / 1,741.5 → 122 (‘z’)", pal["drift"], align="right", bold=False),
    ])

    # Fitted-line summary in the open upper-left space below the 1,741 lookup guide.
    marks.extend([
        _label(34, 1595, f"Least-squares fit: height = {best.step:g} × code {offset_sign} {offset_mag}",
               pal["ok"], align="left"),
        _label(34, 1500, f"Scale K = {best.step:g} threads per ASCII code  (107 pulses)",
               pal["muted"], align="left", bold=False),
    ])

    panel = {
        "type": "group",
        "title": {"text": "Fitted scale: mapping 107 measured pulse heights to ASCII codes",
                  "anchor": "start", "offset": 12, "frame": "group"},
        "data": [
            {"name": "points", "values": pts},
            {"name": "fit", "values": line_pts},
            {"name": "selected", "values": selected},
        ],
        "scales": _scales((30, 130), (350, 2020), PANEL_WIDTH, panel_h),
        "axes": [
            {"orient": "bottom", "scale": "x", "title": "Fitted ASCII code",
             "values": [32, 48, 65, 80, 97, 112, 122, 127]},
            {"orient": "left", "scale": "y", "title": "Pulse height (threads)",
             "values": [500, 750, 1000, 1250, 1500, 1750], "grid": True, "format": "d"},
        ],
        "marks": marks,
        "encode": {"enter": {
            "x": {"value": 90}, "y": {"value": 48},
            "width": {"value": PANEL_WIDTH}, "height": {"value": panel_h},
        }},
    }
    spec = {
        "width": 864, "height": 392, "background": pal["bg"], "autosize": "none",
        "config": {
            "title": {"fontSize": 18, "color": pal["ink"]},
            "axis": {
                "domainColor": pal["rule"], "gridColor": pal["grid"], "tickColor": pal["muted"],
                "labelColor": pal["muted"], "labelFontSize": 13, "labelPadding": 4,
                "titleColor": pal["ink"], "titleFontSize": 15, "titleFontWeight": "normal",
                "titlePadding": 7, "tickSize": 4,
            },
        },
        "marks": [panel],
    }
    path.write_bytes(vlc.vega_to_png(spec, scale=2.5))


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
    verify_replay(pulses, best, len(heights), args.transcript)
    print(f"Verified the fit, {len(pulses)} pulse rows and the decoded text.")

    args.out.mkdir(parents=True, exist_ok=True)
    for theme in PALETTES if args.theme == "both" else [args.theme]:
        plot_waveform(
            samples, pulses, PALETTES[theme],
            args.out / f"baseline-06-waveform-{theme}.png",
            args.out / f"baseline-06-waveform-thumb-{theme}.png",
        )
        plot_fit(pulses, best, PALETTES[theme], args.out / f"baseline-06-decoding-{theme}.png")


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
