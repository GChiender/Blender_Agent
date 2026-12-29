"""Build a named study, reopen the BLEND, and independently import the GLB."""

import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from modeling.build import build

ROOT = Path(__file__).resolve().parent
BLENDER = ["blender", "-b", "--factory-startup", "--disable-autoexec", "--offline-mode"]


def blender(script, *args, scene=None, cwd=None):
    source = [] if scene is None else [str(scene)]
    command = BLENDER + source + ["--python-exit-code", "1", "-P", str(ROOT / script)]
    if args:
        command += ["--", *map(str, args)]
    subprocess.run(command, check=True, cwd=cwd)


def rebuild(study, output, resolution, samples):
    if output.exists() or output.is_symlink():
        raise FileExistsError(f"Choose a new output directory: {output}")
    if not 128 <= resolution <= 4096 or not 1 <= samples <= 512:
        raise ValueError("Expected 128–4096 pixels and 1–512 samples")
    output.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=output.parent.resolve()) as tmp:
        job = Path(tmp) / "study"
        finished = job / "finished"
        photo = study in ("red", "cup")
        if photo:
            subprocess.run(
                [
                    sys.executable,
                    "-B",
                    str(ROOT / "photo_profile.py"),
                    str(ROOT / "gallery/assets" / study / "reference.jpg"),
                    str(ROOT / "photo_examples" / f"{study}.json"),
                    str(job),
                    "--resolution",
                    "384",
                    "--samples",
                    "4",
                ],
                check=True,
            )
            blender(
                "photo_examples/finish.py",
                study,
                finished,
                resolution,
                samples,
                scene=job / "model/profile.blend",
            )
            blender("modeling/revolve.py", "verify", 0, scene=finished / "profile.blend", cwd=finished)
        elif study == "celadon":
            build(ROOT / "modeling/celadon.json", finished, resolution, samples, 2048)
        else:
            blender("calibration/finish.py", study, finished, resolution, samples)
            blender("calibration/check.py", scene=finished / "model.blend")
        calibrated = not photo and study != "celadon"
        report = finished / ("report.json" if calibrated else "reopen.json")
        data = json.loads(report.read_bytes())
        stem = "model" if calibrated else "profile"
        required = [stem + ".blend", stem + ".glb", "hero.png" if calibrated else "profile.png"]
        if study != "celadon":
            required.append("detail.png")
        if not data["glb"]["size_mm"] or any(not (finished / n).stat().st_size for n in required):
            raise ValueError("Incomplete output")
        # Reserve the new directory only after a successful round trip. Move
        # finished last, as a directory, so it can't appear half written.
        output.mkdir()
        if photo:
            for name in ("section.json", "model"):
                (job / name).rename(output / name)
        finished.rename(output / "finished")
    return output / "finished"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", choices=("red", "cup", "celadon", "vase", "bowl", "gu"))
    parser.add_argument("output", type=Path, help="New directory")
    parser.add_argument("--resolution", type=int, default=1440)
    parser.add_argument("--samples", type=int, help="Default 64 for celadon, 48 otherwise")
    args = parser.parse_args()
    if args.samples is None:
        args.samples = 64 if args.study == "celadon" else 48
    try:
        dest = rebuild(**vars(args))
    except (OSError, ValueError, subprocess.CalledProcessError) as exc:
        parser.error(str(exc))
    print(f"Reopened and verified: {dest}")


if __name__ == "__main__":
    main()
