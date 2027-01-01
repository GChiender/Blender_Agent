"""Read pixels from explicit local images in a factory Blender background process."""
import hashlib
import json
from pathlib import Path
import sys
import numpy as np


def wheel_masks():
    """Frozen D1 offsets only, no colours. Each sector has its own pixel list.

    Indices run from the upper left. Duplicate sites from the photo's
    registration transform carry the same weight as in the original probe.
    """
    import io

    raw = Path(__file__).with_name("wheel_sites.npz").read_bytes()
    if hashlib.sha256(raw).hexdigest() != "6499e318da7eab2dfa98885ddb765abba2e5dbe3c638b48d7fab7838beeece2f":
        raise ValueError("Unrecognised D1 sampling grid")
    out = {"ref": {}, "frame": {}}
    with np.load(io.BytesIO(raw), allow_pickle=False) as grid:
        for key in grid.files:
            group, site = key.split("_", 1)
            name, n = site.rsplit("_", 1)
            yy, xx = np.divmod(np.cumsum(grid[key], dtype=np.int64), 4810)
            out[group].setdefault(name, {})[int(n)] = (2742 - yy, xx)
    return {
        group: {
            "shape": (2743, 4810),
            "masks": {label: [items[i] for i in range(len(items))] for label, items in regions.items()},
        } for group, regions in out.items()
    }


def measure_wheel(rgb, shape, masks):
    """Measure caller-supplied RGB display codes, with rows in input order.

    Bind indices to their own frame dimensions. A matching shape alone
    cannot verify crop, camera pose or physical registration.
    """
    if rgb.ndim != 3 or rgb.shape[2] != 3 or tuple(shape) != rgb.shape[:2]:
        raise ValueError("Mismatched sample grid")
    if not isinstance(masks, dict) or not masks:
        raise ValueError("No regions")
    result = {}
    for name, parts in masks.items():
        if not isinstance(parts, (tuple, list)) or len(parts) not in (1, 12):
            raise ValueError("Use one tyre region or twelve metal sectors")
        values = []
        for i in range(len(parts)):
            site = parts[i]
            if not isinstance(site, tuple) or len(site) != 2:
                raise ValueError("Expected row and column indices")
            yy, xx = map(np.asarray, site)
            if (yy.ndim != 1 or not len(yy) or xx.shape != yy.shape
                    or yy.dtype.kind not in "iu" or xx.dtype.kind not in "iu"
                    or yy.min() < 0 or xx.min() < 0
                    or yy.max() >= rgb.shape[0] or xx.max() >= rgb.shape[1]):
                raise ValueError("Invalid or out-of-bounds sampling indices")
            if not np.isfinite(rgb[yy, xx]).all():
                raise ValueError("Non-finite sample")
            # Keep the two display-code conventions separate.
            code16 = np.rint(rgb[yy, xx].clip(0., 1.) * 65535.)
            if len(parts) == 1:
                y = (code16.astype(np.float32) / 257.) @ np.array([.2126, .7152, .0722])
                values = np.percentile(y, (10, 50, 90)).tolist()
            else:
                y = (code16.astype(np.float64) / 257.) @ np.array([.213, .715, .072])
                values.append(float(np.median(y)))
        result[name] = values
    return result


def picture(path, *, reference=False, swatches=None, wheel=None):
    import bpy
    with path.open("rb") as f:
        sig = f.read(8)
    if not (sig == b"\x89PNG\r\n\x1a\n" or reference and sig.startswith(b"\xff\xd8\xff")):
        raise ValueError("Unexpected picture format for this role: " + path.name)
    image = bpy.data.images.load(str(path), check_existing=False)
    try:
        # One convention for *all* roles, including alternate shots without swatches.
        # Hashing a mixture of decoded linear and display-code pixels would hide duplicates.
        image.colorspace_settings.name = "Non-Color"
        w, h = image.size
        if image.source != "FILE" or min(w, h) <= 0:
            raise ValueError(path.name)
        pixels = np.empty(len(image.pixels), dtype=np.float32)
        image.pixels.foreach_get(pixels)
        rgb = pixels.reshape(h, w, -1)[:, :, :3]
        if not np.isfinite(rgb).all() or not (rgb != rgb[0, 0]).any():
            raise ValueError("Blank frame " + path.name)
        # Ignore PNG compression and metadata. Keep RGB at 16-bit precision.
        code = hashlib.sha256()
        for lo in range(0, h, 128):
            code.update(np.rint(rgb[lo:lo+128].clip(0., 1.)*65535).astype("<u2").tobytes())
        meta = dict(pixels=[w, h], rgb=code.hexdigest())
        if wheel is not None:
            meta["wheel"] = measure_wheel(rgb, wheel["shape"], wheel["masks"])
        if swatches:
            if swatches["pixels"] != [w, h]:
                raise ValueError("Unregistered image dimensions.")
            stats = {}
            for label, row in swatches["regions"].items():
                x, y, r, d = row["box"]
                # Blender's image buffer begins at the bottom left.
                patch = np.clip(rgb[h-d:h-y, x:r], 0., 1.).reshape(-1, 3)
                # 8-bit code k maps exactly to 257*k on the 16-bit grid.
                # Recover the integer before the strict comparison at the boundary.
                code16 = np.rint(patch * 65535.).astype(np.int32)
                if "above" in row or "percentile" in row:
                    # Work in display codes. Percentiles use linear interpolation
                    # before conversion, so dark residue and specular rims stay separate.
                    yprime = code16 @ np.array([213, 715, 72], dtype=np.int32)
                    if "above" in row:
                        stats[label] = float(np.mean(yprime > row["above"] * 257000))
                    else:
                        stats[label] = float(np.percentile(yprime, row["percentile"]) / 257000)
                else:
                    stats[label] = (np.median(code16, axis=0) / 257.).tolist()
            meta["stats"] = stats
        return meta
    finally:
        bpy.data.images.remove(image)


def movie(path):
    import bpy
    with path.open("rb") as f:
        if f.read(8)[4:] != b"ftyp":
            raise ValueError("Expected an MP4")
    clip = bpy.data.movieclips.load(str(path))
    try:
        if clip.source != "MOVIE" or clip.frame_duration <= 1 or min(clip.size) <= 0:
            raise ValueError(path.name)
        return dict(pixels=list(clip.size), frames=clip.frame_duration, fps=clip.fps)
    finally:
        bpy.data.movieclips.remove(clip)


if __name__ == "__main__":
    import bpy
    if not bpy.app.background or bpy.data.filepath:
        raise ValueError("Factory session required.")
    roles = json.loads(sys.argv[sys.argv.index("--")+1])
    spec = json.load(sys.stdin) if "--samples" in sys.argv[sys.argv.index("--")+2:] else {}
    grid = wheel_masks() if "--registered-wheels" in sys.argv[sys.argv.index("--")+2:] else None
    # Earlier studies used a distinct wheel baseline. Never sample both prior frames.
    wheel_roles = {"main", "reference", "wheel_prior" if "wheel_prior" in roles else "prior", "anchor"}
    info = {k: movie(Path(path)) if k == "movie" else picture(
        Path(path), reference=k == "reference",
        wheel=grid["ref" if k == "reference" else "frame"]
            if grid is not None and k in wheel_roles else None,
        swatches=spec if k in {"main","reference","prior","anchor"} else None)
        for k, path in roles.items()}
    print("DECODED " + json.dumps(info), flush=True)
