"""Optional, byte-pinned CC0 replacements for the portable Park. No network in Blender."""
from pathlib import Path
import hashlib
import json
import runpy
import sys
import tempfile

HERE = Path(__file__).resolve().parent
# File name, exact byte count, SHA-256, creator, and number of active texture nodes.
FILES = {
    "cloudy_vondelpark_8k.hdr": (
        109009782, "ffabc708a88df70e9617a8e24f93e079d4a746e5538b4dc278dd8627b1a39dd7",
        "Greg Zaal", 2,
    ),
    "greenwich_park_03_8k.hdr": (
        104775593, "9ed8edf52174a7d37d3ca3caa556738ab1e76a4a315d9cd0c9c43380cad55fbf",
        "Andreas Mischok", 2,
    ),
    "grass_ground_diff_4k.jpg": (
        15545899, "a8bca0397c9e21d3bd3fe133b7bf912c0a3a0f3ef791d5779cbfcb729db0998a",
        "Charlotte Baglioni", 1,
    ),
}


def verify(directory):
    """Check size before reading. An unverified file never reaches an image decoder."""
    for name, (size, wanted, _, _) in FILES.items():
        path = directory / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError(f"缺少高清贴图或字节数不符 {name}")
        with path.open("rb") as stream:
            if hashlib.sha256(stream.read(size + 1)).hexdigest() != wanted:
                raise ValueError(f"高清贴图摘要不符 {name}")


def manifest(directory=None):
    if directory is not None:
        verify(directory)
    return dict(
        mode="local" if directory is not None else "download",
        bytes=sum(values[0] for values in FILES.values()),
        files={name: values[1] for name, values in FILES.items()},
        script=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
    )


def fetch(directory):
    """Opt-in download of the three fixed assets into an isolated temporary directory."""
    import http.client
    import urllib.request

    class NoRedirect(urllib.request.HTTPRedirectHandler):
        def redirect_request(self, *args, **kwargs):
            return None

    directory.mkdir()
    opener = urllib.request.build_opener(NoRedirect)
    for name, (size, _, _, _) in FILES.items():
        kind = "HDRIs/hdr/8k/" if name.endswith(".hdr") else "Textures/jpg/4k/grass_ground/"
        url = "https://dl.polyhaven.org/file/ph-assets/" + kind + name
        request = urllib.request.Request(url, headers={"User-Agent": "Blender-Agent/Heritage (CC0 assets)"})
        try:
            with opener.open(request, timeout=75) as source, (directory / name).open("xb") as target:
                if source.status != 200 or source.geturl() != url:
                    raise ValueError(f"高清素材地址或响应异常 {name}")
                left = size
                while left:
                    block = source.read(min(left, 1024 * 1024))
                    if not block:
                        raise ValueError(f"高清素材传输中断 {name}")
                    target.write(block)
                    left -= len(block)
                if source.read(1):
                    raise ValueError(f"高清素材大小变化 {name}")
        except (OSError, http.client.HTTPException) as exc:
            raise RuntimeError(f"读取 {name} 失败。也可用 --textures 指定已下载的文件夹。") from exc
    verify(directory)


def identity(filename, creator, *, small=False):
    dimensions = [8192, 4096] if filename.endswith(".hdr") else [4096, 4096]
    space = "Linear Rec.709" if filename.endswith(".hdr") else "sRGB"
    if small:
        filename = filename.replace("_8k.", "_1k.").replace("_4k.", "_1k.")
        dimensions = [1024, 512] if filename.endswith(".hdr") else [1024, 1024]
    return Path(filename).stem + "  •  " + creator, "//assets/" + filename, dimensions, space


def active_images(scene):
    """Bind each park texture to its own output, shader and active receiving sockets."""
    upstream = runpy.run_path(str(HERE / "audit.py"))["upstream"]
    clouds = "cloudy_vondelpark_8k.hdr"
    trees = "greenwich_park_03_8k.hdr"
    albedo = "grass_ground_diff_4k.jpg"
    normal = "grass_ground_nor_gl_4k.jpg"
    controls = {
        None: [
            ("Environment Texture", clouds, [("Sky profile", "Color"), ("Cloud layer", "Color1"),
                                               ("Map Range.001", "Value")]),
            ("Environment Texture.001", trees, [("Gamma", "Color")]),
        ],
        "House   /   Blue window": [("Environment Texture", trees, [("Vector Math.004", "Vector")])],
        "South lawn   /   Sky silk": [("Environment Texture", clouds, [("Vector Math.003", "Vector")])],
        "Field   /   Short grass": [
            ("Image Texture", albedo, [("Vector Math", "Vector")]),
            ("Image Texture.001", normal, [("Normal Map", "Color")]),
        ],
    }
    active = {}
    for owner, expected in controls.items():
        if owner is None:
            surface = scene.world
        else:
            obj = scene.objects.get(owner)
            if obj is None or obj.hide_render:
                raise ValueError(f"Missing park object {owner}")
            surface = obj.active_material
        if surface is None or not surface.use_nodes:
            raise ValueError(f"No node tree on {owner}")
        nodes = upstream(surface.node_tree, "OUTPUT_WORLD" if owner is None else "OUTPUT_MATERIAL")
        images = {n.name: n for n in nodes if getattr(n, "image", None)}
        if set(images) != {spec[0] for spec in expected}:
            raise ValueError(f"Missing or additional active textures on {owner}")
        for name, filename, connections in expected:
            node = images[name]
            links = [(link.to_node.name, link.to_socket.name) for link in node.outputs["Color"].links
                     if link.is_valid and not link.is_muted and link.to_node in nodes]
            if sorted(links) != sorted(connections) or node.image.filepath != "//assets/" + filename:
                raise ValueError(f"Wrong active texture or output on {owner} / {name}")
            active.setdefault(filename, []).append(node.image)
    ground, = active.pop(normal)
    if (ground.colorspace_settings.name != "Non-Color" or list(ground.size) != [4096, 4096]
            or not ground.packed_file or ground.packed_file.size != 24470903
            or hashlib.sha256(ground.packed_file.data).hexdigest()
            != "f7c89e09273625a5b7b1acece98e339f7ea27ef34c45736e86008e6556d5dbad"):
        raise ValueError("Wrong grass normals")
    return active


def check_packed():
    import bpy
    scene = bpy.context.scene
    runpy.run_path(str(HERE / "build.py"))["verify"](scene)
    active = active_images(scene)
    report = {}
    for name, (size, expected, creator, count) in FILES.items():
        label, path, dimensions, space = identity(name, creator)
        image = bpy.data.images[label]
        if (active.get(name) != [image] * count or len(image.packed_files) != 1 or image.packed_files[0].filepath != path
                or image.filepath != path or image.colorspace_settings.name != space
                or image.packed_file.size != size or list(image.size) != dimensions):
            raise ValueError(f"高清贴图、色彩空间或活动材质不匹配 {name}")
        digest = hashlib.sha256(image.packed_file.data).hexdigest()
        if digest != expected:
            raise ValueError(f"打包贴图摘要不符 {name}")
        report[name] = digest
    return report


def upgrade(source_hash, directory, output):
    import bpy
    tools = runpy.run_path(str(HERE.parent / "heritage_workshop.py"))
    original = Path(bpy.data.filepath)
    if (tools["digest"](original) != source_hash or output.is_symlink() or output.exists()
            or output.suffix != ".blend"):
        raise ValueError("Use the verified temporary copy and a new output")
    runpy.run_path(str(HERE / "build.py"))["verify"](bpy.context.scene)
    verify(directory)
    images = bpy.data.images
    for name, (size, expected, creator, _) in FILES.items():
        label, path, dims, space = identity(name, creator, small=True)
        old = images[label]
        if (old.filepath != path or list(old.size) != dims
                or old.colorspace_settings.name != space or not old.packed_file):
            raise ValueError(f"Missing original Park image {label}")
        with (directory / name).open("rb") as f:
            data = f.read(size + 1)
        if hashlib.sha256(data).hexdigest() != expected:
            raise ValueError(f"Source changed {name}")
        title, local, _, _ = identity(name, creator)
        if title in images:
            raise ValueError(f"Existing image {title}")
        image = images.new(title, width=4, height=4)
        image.source = "FILE"
        image.filepath_raw = local
        image.colorspace_settings.name = space
        image.pack(data=data, data_len=len(data))
        del data
        old.user_remap(image)
        if old.users:
            raise ValueError("Old environment still referenced")
        images.remove(old)
    bpy.context.view_layer.update()
    with tempfile.TemporaryDirectory(dir=output.parent) as folder:
        path = Path(folder) / output.name
        saved = bpy.ops.wm.save_as_mainfile(filepath=str(path), compress=True, relative_remap=False, copy=True)
        if saved != {"FINISHED"} or not path.is_file() or tools["digest"](original) != source_hash:
            raise RuntimeError("High resolution assembly incomplete")
        tools["transfer"](path, output)


if __name__ == "__main__":
    import bpy

    if not bpy.app.background or bpy.app.online_access:
        raise RuntimeError("Offline background process required")
    args = sys.argv[sys.argv.index("--") + 1:]
    if len(args) == 3:
        upgrade(args[0], Path(args[1]), Path(args[2]))
    elif len(args) == 1:
        checked = check_packed()
        # Run the regular lighting audit on the very same reopened file.
        runpy.run_path(str(HERE / "audit.py"), run_name="__main__")
        result = Path(args[0])
        audit = json.loads(result.read_text(encoding="utf-8"))
        audit["full_resolution"] = checked
        result.write_text(json.dumps(audit, ensure_ascii=False, indent=2), encoding="utf-8")
    else:
        raise ValueError("Expected build or inspection arguments")
