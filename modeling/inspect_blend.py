"""Collect Blender evidence from explicitly named geometry. Run via Blender -b -Y.

Example: blender -b --factory-startup --offline-mode -Y --python-exit-code 1
    -P modeling/inspect_blend.py -- car.blend profile.json fresh-measurements.json
No saving, automatic repair, networking or third-party Python is needed.
"""
from pathlib import Path
import hashlib
import math
import json
import sys
import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree


def sha(p):
    h = hashlib.sha256()
    with p.open("rb") as f:
        for buf in iter(lambda: f.read(1 << 20), b""):
            h.update(buf)
    return h.hexdigest()


def world(o, mesh=None):
    data = o.data if mesh is None else mesh
    pts = np.empty((len(data.vertices), 3), dtype=np.float32)
    data.vertices.foreach_get("co", pts.ravel())
    m = np.asarray(o.matrix_world)
    return pts @ m[:3, :3].T + m[:3, 3]


def quad_report(o):
    """Check both triangulations on the control cage, before bevel and solidify."""
    mesh = o.data
    pts = world(o)
    if not len(pts) or not np.isfinite(pts).all():
        raise ValueError(o.name)
    counts = np.empty(len(mesh.polygons), np.int32)
    mesh.polygons.foreach_get("loop_total", counts)
    indices = np.flatnonzero(counts == 4)
    if not len(indices):
        raise ValueError("No quads: " + o.name)
    if len(indices) == len(counts):
        loops = np.empty(len(mesh.loops), np.int32)
        mesh.loops.foreach_get("vertex_index", loops)
        corners = loops.reshape((-1, 4))
    else:
        corners = np.array([mesh.polygons[int(i)].vertices[:] for i in indices])
    vertices = pts[corners].transpose(1, 0, 2)
    # Distinguish a collapsed edge from a deliberately small bevel using the
    # numeric precision of the stored vertex coordinates, in scene units.
    eps = np.spacing(np.float32(np.max(np.abs(pts))))
    short = np.min(np.linalg.norm(vertices-np.roll(vertices, 1, axis=0), axis=2), axis=0) <= eps
    angles = []
    for i in (0, 1):
        a, b, c, d = np.roll(vertices, i, axis=0)
        n, m = np.cross(b-a, c-a), np.cross(c-a, d-a)
        den = np.linalg.norm(n, axis=1)*np.linalg.norm(m, axis=1)
        dots = np.divide((n*m).sum(axis=1), den, out=np.full(len(den), -1.), where=den>0)
        angles.append(np.degrees(np.arccos(np.clip(dots, -1, 1))))
    angle = np.maximum(*angles)
    flipped = angle >= 90.
    bad = flipped | short
    return dict(tested=len(indices), bad=int(bad.sum()), opposed=int(flipped.sum()),
                collapsed=int(short.sum()), max_angle_deg=round(float(angle.max()), 4),
                face_examples=indices[bad][:20].tolist(), omitted_nonquads=len(counts)-len(indices))


def surface_report(obj, graph):
    """Prefer editable quads. Edge-only lathe profiles require generated geometry."""
    if obj.type != 'MESH':
        return dict(basis="unsupported", tested=0, bad=0, issue="not a mesh")
    for basis, target in (("control", obj), ("evaluated", obj.evaluated_get(graph))):
        if target.type == 'MESH' and any(p.loop_total == 4 for p in target.data.polygons):
            return dict(quad_report(target), basis=basis)
    return dict(basis="unmeasured", tested=0, bad=0, issue="no quads",
                omitted_nonquads=len(obj.data.polygons))


def contact(curve, host, graph, stitch=False):
    """Signed distances to a closed mesh, in world space. Curves have a circular radius."""
    eval_host = host.evaluated_get(graph)
    verts = [eval_host.matrix_world @ v.co for v in eval_host.data.vertices]
    tree = BVHTree.FromPolygons(verts, [p.vertices[:] for p in eval_host.data.polygons])
    radius = curve.data.bevel_depth
    scales = curve.matrix_world.to_scale()
    if radius <= 0 or not np.allclose(scales[0], scales):
        raise ValueError("Nonuniform or missing curve radius: " + curve.name)
    offsets = []
    thread_errors = segments = segment_errors = 0
    for sp in curve.data.splines:
        if sp.type != "POLY":
            raise ValueError("A sampled POLY curve is required: " + curve.name)
        def distance_at(p, r):
            if r <= 0:
                raise ValueError("Invalid radius " + curve.name)
            near, normal, face, distance = tree.find_nearest(p)
            if face is None:
                raise ValueError(host.name)
            sign = -1 if (p-near).dot(normal) < 0 else 1
            return distance * sign, r
        points = [(curve.matrix_world @ Vector(pt.co[:3]), radius * pt.radius * scales[0])
                  for pt in sp.points]
        values = [distance_at(*pt) for pt in points]
        offsets.extend(values)
        for (a, ra), (c, rc) in zip(points, points[1:]+(points[:1] if sp.use_cyclic_u else [])):
            mid, r = distance_at((a+c)*.5, (ra+rc)*.5)
            segments += 1
            segment_errors += int(abs(mid)>r)
        if stitch:
            if len(values)<3 or sp.use_cyclic_u:
                # Legacy two-point dashes have no crown. Count that defect and continue
                # measuring the remaining seats and wheels.
                thread_errors += 1
                continue
            thread_errors += int(not (values[0][0]<0 and values[-1][0]<0 and values[len(values)//2][0]>0))
    if not offsets:
        raise ValueError(curve.name)
    buried = sum(d < -r for d, r in offsets)
    floating = sum(d > r for d, r in offsets)
    stitches = len(curve.data.splines) if stitch else 0
    return dict(host=host.name, tested=len(offsets)+segments+stitches, bad=buried+floating+segment_errors+thread_errors,
                points=len(offsets), buried=buried, floating=floating, segments=segments, segment_errors=segment_errors,
                stitches=stitches, thread_errors=thread_errors)


def absent(group, *names, **metadata):
    missing = [name for name in names if name not in group]
    if missing:
        return dict(tested=0, bad=0, issue="object absent", missing=missing, **metadata)
    return None


def overlaps(group, pairs, graph):
    """Count intersecting face pairs for explicitly disjoint components in world space."""
    cache = {}
    def tree(name):
        if name not in cache:
            o = group[name].evaluated_get(graph)
            temp = o.type == "CURVE"
            mesh = o.to_mesh() if temp else o.data
            try:
                if (o.type not in {"MESH", "CURVE"} or mesh is None
                        or not mesh.polygons or not mesh.loop_triangles):
                    raise ValueError("Expected an evaluated mesh " + name)
                points = world(o, mesh)
                if not np.isfinite(points).all():
                    raise ValueError(name)
                tri = np.empty((len(mesh.loop_triangles), 3), dtype=np.int32)
                mesh.loop_triangles.foreach_get("vertices", tri.ravel())
                cache[name] = BVHTree.FromPolygons(points.tolist(), tri.tolist(), all_triangles=True)
            finally:
                if temp:
                    o.to_mesh_clear()
        return cache[name]
    raw = {}
    for i, (left, right) in enumerate(pairs):
        row = absent(group, left, right)
        if row is None:
            n = len(tree(left).overlap(tree(right)))
            row = dict(tested=1, bad=int(n>0), intersections=n)
        raw[f"{i+1}. {left} ↔ {right}"] = row
    return raw


def enclosed_ports(mesh, axis):
    """Label distinct bounded passages using edge cycles around a missed ray.

    Project the mesh onto the plane normal to the ray. For a query point, count
    half-line crossings along each root-to-vertex path in a spanning forest.
    The two path parities plus their connecting edge give winding parity on
    each fundamental cycle. All zero means there is no enclosing mesh loop.
    The computation uses one query at a time, including for large inserts.
    """
    mesh.verts.index_update()
    uv = np.delete(np.array([tuple(v.co) for v in mesh.verts]), axis, axis=1)
    edges = [(e.verts[0].index, e.verts[1].index) for e in mesh.edges]
    adjacent = [[] for _ in uv]
    for i, (a, b) in enumerate(edges):
        adjacent[a].append((b, i))
        adjacent[b].append((a, i))
    # A depth-first walk crosses each tree edge on entry and again on exit.
    walk = []
    first = np.full(len(uv), -1, dtype=np.int32)
    for root in range(len(uv)):
        if first[root] != -1:
            continue
        stack = [(root, len(edges))]
        while stack:
            vertex, edge = stack.pop()
            if vertex == -1:
                walk.append(edge)
            elif first[vertex] == -1:
                first[vertex] = len(walk)
                walk.append(edge)
                stack.append((-1, edge))
                stack.extend(adjacent[vertex])
    walk = np.asarray(walk)
    a, b = np.asarray(edges).T
    u, v = uv[a].T
    du, dv = (uv[b] - uv[a]).T
    # Half-open vertical intervals count a common vertex once, horizontal
    # edges never cross. The final spare bit is the zero-length root edge.
    low, high = np.minimum(v, uv[b, 1]), np.maximum(v, uv[b, 1])
    gradient = np.divide(du, dv, out=np.zeros_like(du), where=dv != 0.)
    crossing = np.zeros(len(edges)+1, dtype=np.uint8)
    groups = {}

    def locate(x, y):
        crossing[:-1] = (low <= y) & (y < high) & (x < u + (y-v)*gradient)
        path = np.bitwise_xor.accumulate(crossing[walk], dtype=np.uint8)[first]
        turns = crossing[:-1] ^ path[a] ^ path[b]
        if not turns.any():
            return 0
        return groups.setdefault(np.packbits(turns).tobytes(), len(groups)+1)
    return locate


def probe_bores(tree, mesh, plan, openings):
    """Test fixed world stations on the insert alone, not the backing plate.

    The first five rays must miss the part, the sixth must hit a rib.  The
    thickness of the mesh determines the starting plane, never the test sites.
    """
    axis = "XYZ".index(plan["axis"])
    direction = Vector((0, 0, 0))
    direction[axis] = 1
    start = min(v.co[axis] for v in mesh.verts) - 1.

    scale = 1000. * bpy.context.scene.unit_settings.scale_length
    locate = enclosed_ports(mesh, axis)
    groups, hits = [], []
    for row in plan["rays_mm"]:
        labels, mask = [], ""
        for a,b in zip(row[::2],row[1::2]):
            # Match the float32 positions used by the Blender ray test.
            uv = Vector((a / scale, b / scale))
            origin = list(uv)
            origin.insert(axis, start)
            hit = tree.ray_cast(Vector(origin), direction)[0] is not None
            if len(mask) < 5:
                labels.append(-1 if hit else locate(*uv))
            mask += "1" if hit else "0"
        hits.append(mask)
        groups.append(labels)
    # Demand distinct enclosed passages, even if the topology reports the
    # expected genus. An outside miss must not substitute for an opening.
    owners = {}
    for i, labels in enumerate(groups):
        for k in labels:
            if k > 0:
                owners.setdefault(k, set()).add(i)
    unframed = 0
    for labels in groups:
        ids = {k for k in labels if k > 0}
        if len(ids) == 1 and len(owners[ids.pop()]) == 1:
            unframed += labels.count(0)
        else:
            unframed += 5 - labels.count(-1)
    stamp = hashlib.sha256(json.dumps(plan, sort_keys=True, allow_nan=False).encode()).hexdigest()
    return dict(bore_axis=plan["axis"], probe_sha256=stamp, bore_hits=hits,
                bore_groups=groups, unframed_paths=unframed,
                blocked_paths=sum(mask[:5].count("1") for mask in hits),
                missed_ribs=sum(mask[5] == "0" for mask in hits),
                wrong_openings=int(openings != len(hits)))


def vent_fit(group, inserts, graph, probes=None):
    """Closed, single-piece perforated inserts, with explicit keep-out neighbours.

    A good Euler count alone can't exclude touching ribs or prove the shape of a
    photographed aperture. Topology and pairwise surface collisions are separate.
    """
    import bmesh
    cache = {}

    def read(name):
        if name in cache:
            return cache[name]
        ob = group[name].evaluated_get(graph)
        bm = bmesh.new()
        try:
            bm.from_mesh(ob.to_mesh())
            bm.transform(ob.matrix_world)
            if not bm.faces:
                raise ValueError("Empty neighbour " + name)
            index = BVHTree.FromBMesh(bm)
            detail = {}
            if name in inserts:
                rest = set(bm.verts)
                components = 0
                while rest:
                    components += 1
                    queue = [rest.pop()]
                    while queue:
                        v = queue.pop()
                        for e in v.link_edges:
                            other = e.other_vert(v)
                            if other in rest:
                                rest.remove(other)
                                queue.append(other)
                closed = all(e.is_manifold and e.is_contiguous for e in bm.edges)
                solid = closed and all(v.is_manifold for v in bm.verts) and bm.calc_volume(signed=True)>0
                chi = len(bm.verts)-len(bm.edges)+len(bm.faces)
                holes = (2-chi)//2 if solid and components == 1 and chi%2 == 0 else 0
                bm.faces.ensure_lookup_table()
                crossings = sum(1 for a, b in index.overlap(index)
                                if a<b and set(bm.faces[a].verts).isdisjoint(bm.faces[b].verts))
                detail = dict(components=components, solid=solid, openings=holes,
                              self_contact=crossings,
                              defective_web=int(holes <= 0 or crossings > 0 or ob.hide_render))
                if probes and name in probes:
                    detail.update(probe_bores(index, bm, probes[name], holes))
            cache[name] = index, detail
            return index, detail
        finally:
            bm.free()
            ob.to_mesh_clear()

    result = {}
    for name, neighbours in inserts.items():
        unavailable = absent(group, name, *neighbours, neighbours=neighbours)
        if unavailable:
            result[name] = unavailable
            continue
        index, detail = read(name)
        counts = {other: len(index.overlap(read(other)[0])) for other in neighbours}
        collisions = sum(bool(n) for n in counts.values())
        extra = 0
        faults = 0
        if "bore_hits" in detail:
            extra = 1 + 6 * len(detail["bore_hits"])
            faults = sum(detail[k] for k in ("blocked_paths","missed_ribs","wrong_openings","unframed_paths"))
        result[name] = dict(detail, tested=1+len(neighbours)+extra,
                            bad=collisions+detail["defective_web"]+faults,
                            neighbours=neighbours, overlaps=collisions, contacts=counts)
    return result


def normal_source(socket):
    """Return (resolved, output socket). Unlinked inputs have no texture."""
    if not socket.is_linked:
        return True, None
    seen = set()
    while socket not in seen:
        seen.add(socket)
        links = [link for link in socket.links if not link.is_muted and link.is_valid]
        if len(links) != 1 or links[0].from_node.mute:
            return False, None
        source = links[0].from_socket
        if source.node.type != "REROUTE":
            return True, source
        socket = source.node.inputs[0]
    return False, None


def assess_layer(material):
    """Return a definite result for a Principled surface and unknown for shader mixes."""
    if not material or not material.use_nodes or not material.node_tree:
        return dict(bad=1, tested=1, issue="no material output")
    tree = material.node_tree
    output = tree.get_output_node("CYCLES")
    if not output:
        return dict(bad=1, tested=1, issue="no active Cycles output")
    socket = output.inputs["Surface"]
    visited = set()
    while True:
        sources = [link.from_node for link in socket.links if link.is_valid and not link.is_muted]
        if not sources:
            return dict(bad=1, tested=1, issue="disconnected surface")
        node = sources[0]
        if node in visited or node.mute:
            return dict(bad=0, tested=0, issue="inspect muted or cyclic path")
        visited.add(node)
        if node.type != "REROUTE":
            break
        socket = node.inputs[0]
    if node.type != "BSDF_PRINCIPLED" or node.inputs["Coat Weight"].is_linked:
        return dict(bad=0, tested=0, issue="inspect composite shader or driven weight")
    coat, layer, base = (node.inputs[k] for k in ("Coat Weight", "Coat Normal", "Normal"))
    layer_ok, top = normal_source(layer)
    base_ok, bottom = normal_source(base)
    if not layer_ok or not base_ok:
        return dict(tested=0, bad=0, issue="unresolved normal path")
    shared = top is not None and top == bottom
    return dict(tested=1, bad=int(coat.default_value <= 0 or shared),
                shared=shared, weight=coat.default_value, material=material.name)


def coating(o):
    # The active material is a UI selection. Count only slots used on polygons.
    indices = np.empty(len(o.data.polygons), np.int32)
    o.data.polygons.foreach_get("material_index", indices)
    if not len(indices):
        return dict(tested=0, bad=0, issue="no faces")
    rows = [assess_layer(o.material_slots[int(i)].material if i < len(o.material_slots) else None)
            for i in np.unique(indices)]
    if len(rows) == 1:
        return rows[0]
    if any(row["bad"] for row in rows):
        return dict(tested=1, bad=1, slots=rows)
    return dict(tested=int(all(r["tested"] for r in rows)), bad=0, slots=rows)


def section_report(obj, station):
    """Probe a declared single-sheet panel in world metres. Exclude designed shut lines.

    Five equidistant rays compare the midline chord sag with immediately flanking
    cuts. An open span means one requested surface did not cover the whole profile.
    This does not imply that the assembled vehicle necessarily has a hole.
    """
    matrix = obj.matrix_world.copy()
    inv = matrix.inverted()
    origin, across, step, ray = (np.asarray(station[k], dtype=float)
                                  for k in ("origin", "across", "step", "ray"))
    axis = inv.to_3x3() @ Vector(ray)
    length = axis.length
    axis.normalize()
    data = np.full((station["count"], 5), np.nan)
    for i, row in enumerate(data):
        for j in range(5):
            p = origin + step*i + across*(j-2)
            hit, local, _, _ = obj.ray_cast(inv @ Vector(p), axis, distance=length)
            if hit:
                row[j] = 1000. * (matrix @ local - Vector(p)).length
    valid = np.isfinite(data).all(axis=1)
    gaps = int((~valid).sum())
    mid, control = 0., 0.
    breaks = np.zeros(len(data), dtype=bool)
    if valid.any():
        sag = .5*np.abs(np.diff(data[valid], axis=1, n=2))
        mid, control = float(sag[:, 1].max()), float(sag[:, ::2].max())
        # Flanks must be taken at the same height. A deep return
        # elsewhere on a panel cannot excuse a local crease here.
        breaks[valid] = sag[:, 1] > sag[:, ::2].max(axis=1) + station["epsilon_mm"]
    faults = ~valid | breaks
    return dict(tested=len(data), bad=int(faults.sum()), mesh=obj.name,
                open_span=gaps, sag_jump=int(breaks.sum()), sag_mm=mid if valid.any() else None,
                adjacent_mm=control if valid.any() else None, examples=np.flatnonzero(faults)[:6].tolist())


def control_grid(scene, spec, mode):
    """Require the actual surface between stations, not just a sequence of points."""
    cfg = spec[mode]
    item = scene.objects.get(spec["mesh"])
    row = dict(tested=0, bad=0, mesh=spec["mesh"], **{mode: cfg})
    if item is None or item.type != "MESH" or item.hide_render:
        return dict(row, issue="missing control grid"), None
    mesh = item.data
    nr, nc = cfg["shape"]
    if nr*nc != len(mesh.vertices):
        return dict(row, issue="grid size changed"), None
    indices = np.arange(nr*nc).reshape(nr, nc)[slice(*cfg["rows"]), slice(*cfg["cols"])]
    # A sequence of arbitrary vertex indices is not evidence of a continuous sheet.
    links = set()
    for lines in (indices, indices.T):
        links.update(zip(lines[:-1].ravel(), lines[1:].ravel()))
    # Loose edges remain after deleting a face. Require a complete quad
    # or the equivalent pair of triangles, with either diagonal.
    vertices = set(indices.ravel())
    candidates = []
    for tri in mesh.loop_triangles:
        p, q, r = sorted(tri.vertices)
        if p in vertices or q in vertices or r in vertices:
            candidates.append((p, q, r))
    if not candidates:
        return dict(row, issue="no surface at stations"), None
    # Numbered vertices can coincide. Transform the edge vectors before
    # testing area, including object scale but excluding translation.
    xyz = np.empty((nr*nc, 3), dtype=np.float32)
    mesh.vertices.foreach_get("co", xyz.ravel())
    frame = np.asarray(item.matrix_world)
    a, b, c = xyz[np.asarray(candidates)].astype(float).transpose(1, 0, 2)
    u, v = (b-a) @ frame[:3, :3].T, (c-a) @ frame[:3, :3].T
    area2 = np.linalg.norm(np.cross(u, v), axis=1)
    scale = np.linalg.norm(u, axis=1)*np.linalg.norm(v, axis=1)
    valid = np.isfinite(area2) & (area2 > np.finfo(float).eps * scale)
    faces = set()
    for (p, q, r), ok in zip(candidates, valid):
        if ok:
            links.difference_update(((p, q), (q, r), (p, r)))
            faces.add((p, q, r))
    for v in indices[:-1, :-1].ravel():
        a, b, c, d = v, v+1, v+nc, v+nc+1
        if not (((a,b,d) in faces and (a,c,d) in faces)
                or ((a,b,c) in faces and (b,c,d) in faces)):
            return dict(row, issue="missing faces in control grid"), None
    if links:
        return dict(row, issue="incomplete control grid"), None
    world = xyz[indices] @ frame[:3, :3].T + frame[:3, 3]
    return row, world


def ridge_report(scene, spec):
    """Measure a directed feature edge on a connected cage in scene units."""
    row, grid = control_grid(scene, spec, "ridge")
    if grid is None:
        return row
    cfg = spec["ridge"]
    mm = 1000. * scene.unit_settings.scale_length
    if not np.isfinite(grid).all() or not np.isfinite(mm) or mm <= 0:
        return dict(row, issue="invalid control grid or unit scale")
    by_col = cfg["walk"] == "cols"
    lines = grid if by_col else grid.transpose(1, 0, 2)
    origin = cfg["rows" if by_col else "cols"][0]

    def component(points, axis):
        return (points[:, "XYZ".index(axis[1])] * (mm if axis[0] == "+" else -mm)).tolist()

    profiles = []
    for i, line in enumerate(lines, origin):
        u = component(line, cfg["along"])
        z = component(line, cfg["rise"])
        if any(b <= a for a,b in zip(u, u[1:])):
            return dict(row, issue="invalid directed ridge stations", index=i)
        reverse = math.fsum(max(0., a-b) for a,b in zip(z, z[1:]))
        profiles.append(dict(index=i, u_mm=u, height_mm=z, reverse_mm=reverse))
    failed = sum(x["reverse_mm"] > 0 for x in profiles)
    return dict(row, tested=len(profiles), bad=failed, ridge_drop=failed, profiles=profiles)


def optical_report(scene, spec):
    if "ridge" in spec:
        return ridge_report(scene, spec)
    if "sweep" in spec:
        return sweep_report(scene, spec)
    return specular_report(scene, spec)


def sweep_report(scene, spec):
    """Compare inclination on matching station lines, outside designed creases.

    Each row advances along a strip, with world Z as height. Registration
    uses XY station coordinates, so a height correction will remain comparable.
    """
    cfg = spec["sweep"]
    row, world = control_grid(scene, spec, "sweep")
    if world is None:
        return row
    item = scene.objects[spec["mesh"]]
    steps = np.diff(world, axis=0)
    flat = np.linalg.norm(steps[:, :, :2], axis=2)
    if not np.isfinite(world).all() or (flat <= 0).any():
        return dict(row, issue="invalid horizontal station interval")
    tilt = np.degrees(np.arctan2(steps[:, :, 2], flat))
    turns = np.diff(tilt, axis=0)
    wrong_way = turns if cfg["slope"] == "decreasing" else -turns
    back = np.maximum(0., wrong_way).sum(axis=0)
    # Bind the sweep to the same part, design intent and stations.
    h = hashlib.sha256(json.dumps([item.name, cfg], sort_keys=True).encode())
    h.update(world[:, :, :2].astype("<f8").tobytes())
    data = dict(strips=len(back), turns=int(turns.size), stations=h.hexdigest(),
                mean_back_deg=float(back.mean()), worst_back_deg=float(back.max()),
                peak_deg=float(np.abs(turns).max()), rms_deg=float(np.sqrt((turns**2).mean())))
    row["measurement"] = data
    prior = spec.get("prior")
    if not prior or prior["stations"] != data["stations"]:
        return dict(row, issue="need reference with identical longitudinal stations")
    # No global tolerance: the reference is an explicit *failed* control, not an approval target.
    metrics = ("mean_back_deg", "worst_back_deg", "peak_deg", "rms_deg")
    bad = int(any(data[k] >= prior[k] for k in metrics))
    return dict(row, tested=1, bad=bad, reverse_turn=bad)


def specular_report(scene, spec):
    """Compare identical pinhole samples of one named smooth control surface.

    Ignore other objects and materials. The purpose is to expose folds which
    persist after a topology repair. This does not measure a gloss standard.
    """
    from mathutils.geometry import barycentric_transform

    mesh_name = spec["mesh"]
    left, top, right, bottom = spec["box"]
    item = scene.objects.get(mesh_name)
    cam = scene.camera
    result = dict(tested=0, bad=0, mesh=mesh_name, box=spec["box"])
    if item is None or item.type != "MESH" or item.hide_render or not item.data.polygons:
        return dict(result, issue="missing control mesh")
    render = scene.render
    w, h = render.resolution_x, render.resolution_y
    if (cam is None or cam.type != "CAMERA" or cam.data.type != "PERSP" or
            render.pixel_aspect_x != render.pixel_aspect_y or cam.data.sensor_fit == "VERTICAL" or
            render.resolution_percentage != 100 or h > w or right > w or bottom > h):
        return dict(result, issue="pinhole or full-size frame not available")
    c = cam.data
    basis = [mesh_name, spec["box"], w, h, c.lens, c.sensor_width, c.shift_x,
             c.shift_y, [list(row) for row in cam.matrix_world]]
    pose = hashlib.sha256(json.dumps(basis).encode()).hexdigest()
    # Triangle corner normals also respect split normals at hard edges.
    mesh = item.data
    mesh.calc_loop_triangles()
    vertices = [item.matrix_world @ v.co for v in mesh.vertices]
    faces = [tuple(f.vertices) for f in mesh.loop_triangles]
    loops = [tuple(f.loops) for f in mesh.loop_triangles]
    nm = item.matrix_world.to_3x3().inverted_safe().transposed()
    normals = [(nm @ v.vector).normalized() for v in mesh.corner_normals]
    tree = BVHTree.FromPolygons(vertices, faces, all_triangles=True)
    eye = cam.matrix_world.translation
    x, y, back = cam.matrix_world.to_3x3().normalized().col
    frame = np.full((bottom-top, right-left, 3), np.nan)
    origin = -back*(w*c.lens/c.sensor_width)
    x0, y0 = w*(.5-c.shift_x), h*.5+w*c.shift_y
    for i, row in enumerate(frame):
        # Form the horizontal coordinate in one operation. A crop-relative
        # sum shifts float32 rays across tiny control triangles near the rim.
        start = origin - y*(top+i+.5-y0)
        for j in range(len(row)):
            d = (start+x*(left+j+.5-x0)).normalized()
            pos, _, k, _ = tree.ray_cast(eye,d)
            if k is None:
                continue
            n = barycentric_transform(pos, *(vertices[a] for a in faces[k]),
                                      *(normals[a] for a in loops[k])).normalized()
            if n.length_squared > 0.:
                row[j] = d.reflect(n)
    def differences(order):
        a = np.concatenate([np.linalg.norm(np.diff(frame, order, axis=k), axis=2).ravel() for k in (0,1)])
        return a[np.isfinite(a)]
    first, second = differences(1), differences(2)
    if not first.size or not second.size:
        return dict(result, issue="no connected set of three valid samples")
    data = dict(pose=pose, mask=hashlib.sha256(np.isfinite(frame[:,:,0]).tobytes()).hexdigest(),
                pairs=len(first), triples=len(second), rms=float(np.sqrt(np.mean(second**2))),
                peak_deg=float(np.degrees(2*np.arcsin(min(first.max()/2., 1.)))))
    result["measurement"] = data
    prior = spec.get("prior")
    if not prior or any(prior[k] != data[k] for k in ("pose","mask","pairs","triples")):
        return dict(result, issue="need a matching reference, camera and coverage")
    # The supplied region is a known failure, not a universal acceptable angle.
    bad = int(data["peak_deg"] >= prior["peak_deg"] or data["rms"] >= prior["rms"])
    return dict(result, tested=1, bad=bad, crease=bad)


def stripe_factor(material, attribute):
    """Recognise a connected point-attribute chart under the existing clearcoat."""
    if not material or not material.use_nodes:
        return False
    def inbound(socket):
        edges = [link for link in socket.links if link.is_valid and not link.is_muted]
        if len(edges) != 1 or edges[0].from_node.mute:
            return None
        return edges[0].from_node
    tree = material.node_tree
    out = tree.get_output_node("CYCLES")
    bs = inbound(out.inputs["Surface"]) if out else None
    if not bs or bs.type != "BSDF_PRINCIPLED":
        return False
    mix = inbound(bs.inputs["Base Color"])
    if not mix or mix.type != "MIX_RGB" or mix.blend_type != "MIX":
        return False
    carrier = inbound(mix.inputs[0])
    if not carrier or carrier.type != "GROUP" or not carrier.node_tree or len(carrier.outputs)!=1:
        return False
    output = next((n for n in carrier.node_tree.nodes if n.type=="GROUP_OUTPUT" and n.is_active_output), None)
    # The first component is signed distance, the second is local half-width.
    gain = inbound(output.inputs[0]) if output else None
    if (not gain or gain.type != "MATH" or gain.operation != "MULTIPLY_ADD"
            or any(gain.inputs[i].is_linked for i in (1,2)) or not gain.use_clamp
            or gain.inputs[1].default_value <= 0 or gain.inputs[2].default_value != 0):
        return False
    gap = inbound(gain.inputs[0])
    if not gap or gap.type != "MATH" or gap.operation != "SUBTRACT":
        return False
    split, absolute = map(inbound, list(gap.inputs)[:2])
    if (not split or split.type != "SEPXYZ" or not absolute or absolute.type != "MATH"
            or absolute.operation != "ABSOLUTE" or inbound(absolute.inputs[0]) != split):
        return False
    attr = inbound(split.inputs[0])
    return bool(attr and attr.type == "ATTRIBUTE" and attr.attribute_type=="GEOMETRY"
                and attr.attribute_name==attribute and split.inputs[0].links[0].from_socket.name=="Vector"
                and gap.inputs[0].links[0].from_socket==split.outputs[1]
                and absolute.inputs[0].links[0].from_socket==split.outputs[0])


def centre_widths(mesh, faces, values):
    """One brush width at the midpoint of each nondegenerate isoline segment.

    A zero-valued common edge counts once if its two incident faces have
    opposite signs. Isolated zero vertices and wholly flat fields do not count.
    This measures the interpolated brush parameter, not developed arc length.
    """
    x = values[faces, 0]
    crosses = (x.min(axis=1) < 0) & (x.max(axis=1) > 0)
    on_edge = (x == 0).sum(axis=1) == 2
    chosen = faces[crosses | on_edge]
    if not len(chosen):
        return np.empty(0)
    coords = np.empty((len(mesh.vertices), 3), np.float32)
    mesh.vertices.foreach_get("co", coords.ravel())
    p = coords[chosen].astype(float)
    area = np.cross(p[:, 1] - p[:, 0], p[:, 2] - p[:, 0])
    chosen = chosen[np.linalg.norm(area, axis=1) > 0]
    x = values[chosen, 0]
    shared = (x == 0).sum(axis=1) == 2
    sides = {}
    for ids, field in zip(chosen[shared], x[shared]):
        edge = tuple(sorted(ids[field == 0]))
        sides.setdefault(edge, set()).add(np.sign(field.sum()))
    widths = [float(values[list(ids), 1].astype(float).sum())
              for ids, signs in sides.items() if len(signs) == 2]
    # On strictly crossing faces the two edges with a positive and a
    # nonpositive endpoint give distinct cuts, even for a single exact zero.
    segment = values[chosen[~shared], :2].astype(float)
    other = np.roll(segment, -1, axis=1)
    hit = (segment[:, :, 0] > 0) != (other[:, :, 0] > 0)
    a, b = segment[hit], other[hit]
    t = -a[:, 0] / (b[:, 0] - a[:, 0])
    half = (1. - t)*a[:, 1] + t*b[:, 1]
    return np.concatenate((half.reshape(-1, 2).sum(axis=1), widths))


def stripe_report(obj, graph, spec):
    """Test the declared editable chart, not the apparent width of an arbitrary decal."""
    row = dict(tested=1,bad=1,missing_paint=1,**spec)
    if obj.type != "MESH" or obj.hide_render:
        return dict(row, reason="没有渲染表面")
    view = obj.evaluated_get(graph)
    mesh = view.data
    key = spec["attribute"]
    attr = mesh.attributes.get(key)
    if not attr or attr.domain!="POINT" or attr.data_type!="FLOAT_VECTOR" or not attr.data:
        return dict(row, reason="缺板面横向坐标")
    values = np.empty((len(attr.data), 3),dtype=np.float32)
    attr.data.foreach_get("vector", values.ravel())
    if not np.isfinite(values).all():
        return dict(row, reason="求值后的横向坐标无效")
    # Bevel interpolation can extrapolate outside [0, half-width] on the
    # return, where the paint is deliberately disconnected. The control
    # chart holds the physical brush setting. Verify actual crossings below.
    control = obj.data.attributes.get(key)
    if (not control or control.domain != "POINT" or control.data_type != "FLOAT_VECTOR"
            or not control.data):
        return dict(row, reason="缺少板件原始彩绘坐标")
    raw = np.empty((len(control.data),3),dtype=np.float32)
    control.data.foreach_get("vector",raw.ravel())
    if not np.isfinite(raw).all() or np.any(raw[:,1]<0):
        return dict(row, reason="无效的横向坐标")
    width = float(raw[:,1].max()) * 2.
    if abs(width - spec["width_mm"]) > 8*np.finfo(np.float32).eps*spec["width_mm"]:
        return dict(row, reason="标称宽度不符", measured_max_mm=width)
    slots = {i for i, slot in enumerate(view.material_slots) if stripe_factor(slot.material,key)}
    if not slots:
        return dict(row, reason="缺少接入当前车漆的彩绘节点")
    tri = np.empty((len(mesh.loop_triangles),3),dtype=np.int32)
    ids = np.empty(len(tri),dtype=np.int32)
    mesh.loop_triangles.foreach_get("vertices",tri.ravel())
    mesh.loop_triangles.foreach_get("polygon_index",ids)
    slot = np.empty(len(mesh.polygons),dtype=np.int32)
    mesh.polygons.foreach_get("material_index",slot)
    faces = tri[np.isin(slot[ids], list(slots))]
    widths = centre_widths(mesh, faces, values)
    count = int(np.count_nonzero(widths > 0))
    if not count:
        return dict(row, reason="活动彩绘面未跨过色带中线")
    full = int(np.isclose(widths, spec["width_mm"], rtol=8*np.finfo(np.float32).eps, atol=0).sum())
    if not full:
        return dict(row, reason="活动彩绘面上没有全宽采样")
    return dict(tested=1,bad=0,missing_paint=0,crossings=count,full_width_samples=full,
                measured_max_mm=width,**spec)


def collect(profile):
    sc = bpy.context.scene
    group = sc.objects
    graph = bpy.context.evaluated_depsgraph_get()
    checks = {}

    def add(key, note, raw):
        if not raw:
            return
        checks[key] = dict(note=note, tested=sum(v["tested"] for v in raw.values()),
                           bad=sum(v["bad"] for v in raw.values()), objects=raw)

    add("surface", "两种对角剖分和精度内塌缩边。优先检查控制笼，无原始四边面时检查修改器求值网格。",
        {n: absent(group, n) or surface_report(group[n], graph) for n in profile.get("surfaces", [])})
    add("seat_contact", "控制点与线段中点距皮面不超过线半径。独立针脚两端入皮，中段露出。",
        {c: absent(group, c, h, host=h) or contact(group[c], group[h], graph, c in profile.get("stitch_curves", []))
         for c, h in profile.get("contact_pairs", {}).items()})
    add("wheel_fit", "只检配置中的独立零件对。求值后三角面相交，不据此断言装配公差或整车无干涉。",
        overlaps(group, profile.get("wheel_pairs", []), graph))
    add("trim_fit", "用同一帧的求值网格检查配置中应分离的装饰件、密封和相邻曲面。视线首命中变化另作对照，不计为穿插。",
        overlaps(group, profile.get("trim_pairs", []), graph))
    add("vent_fit", "每块检查单体闭合、贯通属数、非邻面交叉和指定外邻件。配置孔位后，另查每孔五条透射路径和一条肋命中。",
        vent_fit(group, profile.get("perforated_inserts", {}), graph, profile.get("bore_probes")))
    add("reflection_flow", "在要求连续的同一张外皮上比较中央和两侧截面的弦高，单独标出覆盖不足。需另看镜面反射。",
        {label: absent(group, spec["mesh"], mesh=spec["mesh"])
                or section_report(group[spec["mesh"]].evaluated_get(graph), spec)
         for label, spec in profile.get("continuous_spans", {}).items()})
    add("specular", "镜面窗口和纵截与缺陷基准比较。另查明确指定的单向脊线，逐根回读测站和反向落差，单位为毫米。",
        {name: optical_report(sc, spec)
         for name, spec in profile.get("specular_patches", {}).items()})
    add("livery", "仅检查声明的板面彩绘方案。核对可渲染面、横向属性、标称全宽和活动材质中的中线穿越。外观、断线及运动另验。",
        {name: absent(group, name, **spec) or stripe_report(group[name], graph, spec)
         for name, spec in profile.get("painted_bands", {}).items()})
    paints = {name: absent(group, name) or coating(group[name].evaluated_get(graph))
              for name in profile.get("coated_panels", [])}
    add("clearcoat", "逐一核对已赋面漆层到活动 Cycles 输出的路径与清漆法线。复杂混合保留待查。", paints)
    hidden = list(bpy.utils.blend_paths(absolute=True, packed=False))
    camera = sc.camera and sc.camera.type == "CAMERA" and sc.camera.name in sc.objects
    checks["portable"] = dict(tested=2, bad=int(bool(hidden or bpy.data.libraries)) + int(not camera),
                              note="离线重开检查未打包路径、外链库与场景相机。",
                              camera=sc.camera.name if camera else None)
    return checks


def main():
    blend, src, target = (Path(v).resolve() for v in sys.argv[sys.argv.index("--")+1:])
    if target.exists() or not blend.is_file() or not bpy.app.background or bpy.data.filepath:
        raise ValueError("Start from a background factory session with a fresh output path.")
    source, config = sha(blend), sha(src)
    if bpy.ops.wm.open_mainfile(filepath=str(blend), use_scripts=False) != {"FINISHED"}:
        raise ValueError("Failed to load model")
    checks = collect(json.loads(src.read_text(encoding="utf-8")))
    if source != sha(blend) or config != sha(src):
        raise ValueError("Model changed during observation")
    payload = dict(inputs={"model": source}, profile_sha256=config, blender=bpy.app.version_string,
                   tool_sha256=sha(Path(__file__)), scene=bpy.context.scene.name,
                   capabilities={"portable": "external+camera", "clearcoat": "active+slots+reroute",
                                 "reflection_flow": "local-chord", "specular": "normal-ray-v1", "livery": "surface-chart-v2"},
                   checks=checks)
    with target.open("x", encoding="utf-8") as out:
        json.dump(payload, out, ensure_ascii=False, indent=2)
    print("MEASURE", {k:(v["tested"],v["bad"]) for k,v in checks.items()}, flush=True)


if __name__ == "__main__":
    main()
