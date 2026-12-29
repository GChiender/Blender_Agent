"""Turn a JARVIS radius/height section (mm) into an editable Blender study."""

import argparse
import hashlib
import json
import math
from pathlib import Path
import re
import struct
import subprocess
import sys
import tempfile

if __package__ and "." in __package__:
    from ..png_clean import clean_bytes
else:
    if not __package__:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from png_clean import clean_bytes

# Rounding from subtracting decimal coordinates, independent of mesh tolerances.
ROUNDING_MM = 1e-9


def check_contour(points):
    """Reject non-simple contours and degenerate edges."""
    if not isinstance(points, list) or not 3 <= len(points) <= 512:
        raise ValueError("Expected 3–512 [radius, height] points in millimeters")
    for p in points:
        if not (
            isinstance(p, list)
            and len(p) == 2
            and all(type(v) in (int, float) and abs(v) <= 1000 for v in p)
            and (p[0] == 0 or p[0] >= 0.1)
        ):
            raise ValueError("Coordinates must be finite within ±1000 mm, radius 0 or ≥0.1 mm")
    if len({tuple(p) for p in points}) != len(points):
        raise ValueError("Repeated point: the section closes automatically")

    def turn(p, q, r):
        det = (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
        return 1 if det > 1e-8 else -1 if det < -1e-8 else 0

    edges = list(zip(points, points[1:] + points[:1]))
    for i, (p, q) in enumerate(edges):
        if math.dist(p, q) < 0.01 - ROUNDING_MM or not turn(p, q, edges[(i + 1) % len(edges)][1]):
            raise ValueError("Merge collinear edges and remove segments shorter than 0.01 mm")
        for r, s in edges[i + 2 :]:
            if p == s or any(
                max(p[j], q[j]) < min(r[j], s[j]) or max(r[j], s[j]) < min(p[j], q[j]) for j in (0, 1)
            ):
                continue
            if turn(p, q, r) * turn(p, q, s) <= 0 and turn(r, s, p) * turn(r, s, q) <= 0:
                raise ValueError("Section crosses or touches itself")


def design(request):
    """Normalize a section and independently integrate its nominal material volume."""
    if not isinstance(request, dict) or request.get("stock", "revolve") != "revolve":
        raise ValueError("Only revolve sections are supported")
    check_contour(request.get("profile_mm"))
    profile = request["profile_mm"].copy()
    # Integrate r(z)^2 on each directed edge. The return wall subtracts the void.
    integral = (
        math.fsum(
            (r * r + r * s + s * s) * (v - z)
            for (r, z), (s, v) in zip(profile, profile[1:] + profile[:1])
        )
        / 3
    )
    if not math.isfinite(integral) or abs(integral) < 1e-8:
        raise ValueError("Insufficient swept volume")
    if integral < 0:
        profile.reverse()
    axis = [i for i, (r, z) in enumerate(profile) if not r]
    if axis:
        if len(axis) != 2 or (axis[1] - axis[0]) not in {1, len(profile) - 1}:
            raise ValueError("A closed base requires one continuous edge on the axis")
        first = axis[1] if axis[1] - axis[0] == 1 else 0
    else:
        first = profile.index(min(profile))
    profile = profile[first:] + profile[:first]
    radii, heights = zip(*profile)
    diameter = 2 * max(radii)
    size = [diameter, diameter, max(heights) - min(heights)]
    n = request.get("segments", 192)
    if type(n) is not int or not 32 <= n <= 512 or n % 4:
        raise ValueError("segments must be a multiple of four in [32, 512]")
    declared = request.get("size_mm", size)
    if not (
        isinstance(declared, list)
        and len(declared) == 3
        and all(
            type(v) in (int, float) and 0 < v <= 2000 and abs(v - want) <= ROUNDING_MM
            for v, want in zip(declared, size)
        )
    ):
        raise ValueError("size_mm differs from diameter, diameter, height")
    glaze = request.get("glaze", "#78a99e")
    if not isinstance(glaze, str) or not re.fullmatch("#[0-9A-Fa-f]{6}", glaze):
        raise ValueError("glaze must be #RRGGBB")
    return dict(
        glaze=glaze,
        segments=n,
        stock="revolve",
        size_mm=size,
        profile_mm=profile,
        genus=int(not axis),
        volume_mm3=math.pi * abs(integral),
        mesh_mm3=n / 2 * math.sin(math.tau / n) * abs(integral),
    )


def build(source, target, resolution=1080, samples=32, bake_size=0):
    """Stage and recheck the result in a fresh process before publishing."""
    if target.exists() or target.is_symlink():
        raise FileExistsError(f"Choose a new output directory: {target}")
    if not 128 <= resolution <= 4096 or not 1 <= samples <= 512:
        raise ValueError("Expected 128–4096 pixels and 1–512 samples")
    if bake_size not in (0, 256, 512, 1024, 2048, 4096):
        raise ValueError("Use zero for a solid GLB or a power of two from 256 to 4096")
    with source.open("rb") as f:
        raw = f.read(65537)
    if len(raw) > 65536:
        raise ValueError("Section file exceeds 64 KiB")
    spec = design(json.loads(raw))
    driver = Path(__file__).resolve().with_name("revolve.py")
    base = ["blender", "-b", "--factory-startup", "--disable-autoexec", "--offline-mode"]
    args = ["--python-exit-code", "1", "-P", str(driver), "--"]
    target.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=target.parent.resolve()) as tmp:
        work = Path(tmp)
        (work / "design.json").write_text(json.dumps(spec, indent=2) + "\n", encoding="utf8")
        subprocess.run(
            base + args + ["create", str(resolution), str(samples), str(bake_size)], cwd=work, check=True
        )
        # Blender adds its absolute temporary source path even with the visual stamp off.
        png = work / "profile.png"
        png.write_bytes(clean_bytes(png.read_bytes(), keep_profile=True))
        native = work / "profile.blend"
        with native.open("rb") as f:
            if f.read(7) != b"BLENDER" or native.stat().st_size < 1024:
                raise ValueError("Unexpected Blender project")
        with (work / "profile.glb").open("rb") as f:
            if f.read(12) != struct.pack("<4sII", b"glTF", 2, (work / "profile.glb").stat().st_size):
                raise ValueError("Invalid GLB header")
        originals = ("design.json", "profile.blend", "profile.glb", "profile.png")

        def hashes():
            return {name: hashlib.sha256((work / name).read_bytes()).hexdigest() for name in originals}

        before = hashes()
        subprocess.run(base + [str(native)] + args + ["verify", str(bake_size)], cwd=work, check=True)
        if before != hashes():
            raise ValueError("Reopening modified a source file")
        report = json.loads((work / "reopen.json").read_bytes())
        if not report["active_screw"] or report["resolution"] != [resolution, resolution]:
            raise ValueError("Missing modifier or incorrect preview resolution")
        # Reserve the destination only after all Blender checks have passed.
        target.mkdir()
        for name in (*originals, "reopen.json"):
            (work / name).rename(target / name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="JSON with profile_mm")
    parser.add_argument("target", type=Path, help="New directory")
    parser.add_argument("--resolution", type=int, default=1080)
    parser.add_argument("--samples", type=int, default=32)
    parser.add_argument(
        "--bake-size", type=int, default=0, help="Embed a square glaze texture in the GLB"
    )
    try:
        build(**vars(parser.parse_args()))
    except (OSError, ValueError, subprocess.CalledProcessError) as error:
        parser.error(str(error))
