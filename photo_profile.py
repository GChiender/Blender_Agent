"""Trace a near-frontal rotational vessel. Input guide rows [y, axis_x, radius] in pixels."""

import argparse
import hashlib
import json
from pathlib import Path
import math

import numpy as np
from PIL import Image, ImageOps

from modeling.build import build, design


def fit(rgb, *, height, diameter, wall, floor, guides, glaze="#925046", rim=False):
    """Use the two visible sides. Interior, lip and floor are explicit assumptions."""
    h, w = rgb.shape[:2]
    if type(rim) is not bool or any(
        type(v) not in (int, float) or not math.isfinite(v) for v in (height, diameter, wall, floor)
    ):
        raise ValueError("Use JSON numbers for millimeters and a boolean for rim")
    if not (
        isinstance(guides, list)
        and all(
            isinstance(row, list) and len(row) == 3 and all(type(x) in (int, float) for x in row)
            for row in guides
        )
    ):
        raise ValueError("Supply numeric guide triples in pixels")
    g = np.asarray(guides, dtype=float)
    if (
        g.ndim != 2
        or g.shape[1] != 3
        or len(g) < 2
        or not np.isfinite(g).all()
        or np.any(np.diff(g[:, 0]) <= 0)
        or g[0, 0] < 0
        or g[-1, 0] >= h
        or g[-1, 0] - g[0, 0] < 60
        or np.min(g[:, 2]) < 6
        or np.any(g[:, 1] - g[:, 2] < 2)
        or np.any(g[:, 1] + g[:, 2] >= w - 2)
    ):
        raise ValueError("Supply increasing [y, center x, radius] guides inside the photo")
    if not (
        0 < height <= 1000 and 0 < diameter <= 2000 and 0 < floor < height and 0.1 <= wall < diameter / 2
    ):
        raise ValueError("Check wall, floor, height and diameter in mm")
    ys = np.arange(math.ceil(g[0, 0]), math.floor(g[-1, 0]) + 1)
    centers, radius = (np.interp(ys, g[:, 0], g[:, i]) for i in (1, 2))
    step = max(1, round(w / 900))
    traces, evidence = [], []
    # Restrict each search to a band so specular edges near the axis cannot win.
    for sign in (-1, 1):
        edges, contrast = [], []
        for y, center, r in zip(ys, centers, radius):
            band = max(r * 0.16, w * 0.025)
            offsets = np.arange(max(3, round(r - band)), round(r + band) + 1)
            xs = np.rint(center + sign * offsets).astype(int)
            valid = (xs >= step) & (xs + step < w)
            xs = xs[valid]
            if not len(xs):
                raise ValueError("Guides miss the frame")
            delta = rgb[y, xs + step].astype(float) - rgb[y, xs - step]
            strength = np.linalg.norm(delta, axis=1)
            # A highlight can be stronger than the silhouette. Penalize an
            # edge with a different outward flank from this row's background.
            background = np.median(rgb[y, xs[-max(2, len(xs) // 10) :]], axis=0)
            flank = np.linalg.norm(rgb[y, xs + sign * step] - background, axis=1)
            u = (offsets[valid] - r) / band
            scores = np.log1p(strength) - 0.72 * u * u + 0.35 * u - 2 * np.log1p(flank / 14)
            k = scores.argmax()
            edges.append(abs(xs[k] - center))
            contrast.append(strength[k])
        traces.append(np.asarray(edges))
        evidence.append(contrast)
    if min(np.median(evidence, axis=1)) < 7:
        raise ValueError("Insufficient contrast on one or both sides")
    left, right = traces
    measured = (left + right) / 2
    # Symmetric median and Gaussian kernels, then resample at fixed object heights.
    span = max(1, len(ys) // 260)
    filtered = np.median(
        np.lib.stride_tricks.sliding_window_view(np.pad(measured, span, mode="edge"), span * 2 + 1),
        axis=1,
    )
    kernel = np.exp(-0.5 * (np.arange(-3 * span, 3 * span + 1) / span) ** 2)
    smooth = np.convolve(np.pad(filtered, span * 3, mode="edge"), kernel / kernel.sum(), "valid")
    z = np.linspace(0.0, height, 161)
    rr = np.interp(z, np.linspace(0.0, height, len(ys)), smooth[::-1])
    rr *= diameter / (2 * (rr[-1] if rim else max(rr)))
    if min(rr[z >= floor]) <= wall + 0.25 or np.interp(floor, z, rr) <= wall + 0.25:
        raise ValueError("Assumed wall closes the cavity")
    # Position the upper rim as a rounded turn, never a zero-thickness plane.
    lip = min(wall / 2, height / 400, (height - floor) / 4)
    if lip < 0.04:
        raise ValueError("Too little height for a stable rim")
    sections = [[0.0, 0.0]]

    def add(r, v):
        p = [round(float(r), 5), round(float(v), 5)]
        while len(sections) > 1:
            (a, b), (c, d) = sections[-2:]
            if abs((c - a) * (p[1] - b) - (d - b) * (p[0] - a)) > 1e-8:
                break
            sections.pop()
        sections.append(p)

    for r, v in zip(rr[:-1], z[:-1]):
        add(r, v)
    top = rr[-1]
    for t in np.linspace(0, math.pi, 9):
        add(top - wall / 2 + wall / 2 * math.cos(t), height - lip + lip * math.sin(t))
    for r, v in zip(rr[-2::-1], z[-2::-1]):
        if v > floor + 0.02:
            add(r - wall, v)
    add(np.interp(floor, z, rr) - wall, floor)
    add(0, floor)
    result = dict(
        stock="revolve",
        profile_mm=sections,
        glaze=glaze,
        segments=192,
        photo=dict(
            median_pair_error_px=float(np.median(np.abs(left - right))),
            rows=len(ys),
            rim_radius_mm=float(top),
            wall_mm=wall,
            cavity_floor_mm=floor,
            diameter_at="rim" if rim else "widest",
        ),
    )
    design(result)
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("photo", type=Path)
    parser.add_argument("guides", type=Path)
    parser.add_argument("output", type=Path, help="New directory for the trace and model")
    parser.add_argument("--resolution", type=int, default=1080)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument("--trace-only", action="store_true")
    args = parser.parse_args()
    config = json.loads(args.guides.read_text(encoding="utf8"))
    with Image.open(args.photo) as src:
        if src.width * src.height > 32_000_000:
            parser.error("Photograph exceeds 32 megapixels")
        pixels = np.asarray(ImageOps.exif_transpose(src).convert("RGB"))
    spec = fit(pixels, **config)
    spec["photo"].update(guides=config, sha256=hashlib.sha256(args.photo.read_bytes()).hexdigest())
    args.output.mkdir(parents=True, exist_ok=False)
    path = args.output / "section.json"
    path.write_text(json.dumps(spec, indent=2) + "\n", encoding="utf8")
    print(json.dumps(spec["photo"], ensure_ascii=False), flush=True)
    if not args.trace_only:
        build(path, args.output / "model", resolution=args.resolution, samples=args.samples)


if __name__ == "__main__":
    main()
