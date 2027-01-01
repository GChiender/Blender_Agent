"""Inspect named Parade geometry after reopening it, without trusting in-file audit tags."""
import hashlib, json, math, runpy, sys
from pathlib import Path
import bpy
import numpy as np

HERE=Path(__file__).resolve().parent
PREV=HERE.parent/"phantom" if (HERE.parent/"phantom"/"recipe.json").is_file() else HERE.parent
read_previous=runpy.run_path(str(PREV/"measure.py"))
evaluate=runpy.run_path(str(PREV/"detail_audit.py"))["value"]

def atom(data):
    if isinstance(data,(str,int,bool,type(None))):return data
    if isinstance(data,float):return round(data,7)
    return [atom(v) for v in data]

def digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False).encode()).hexdigest()

def shader(m):
    if m is None:return None
    if not m.use_nodes:return [m.name,atom(m.diffuse_color)]
    tree=m.node_tree
    result={}
    for n in tree.nodes:
        settings={k:getattr(n,k) for k in ("type","operation","blend_type","mute","attribute_name","distribution","space","interpolation_type","vector_type","convert_from","convert_to","direction_type","invert","data_type","clamp_type","use_clamp","use_clamp_result","use_clamp_factor","transform_space","noise_dimensions","normalize","feature","projection","gradient_type","wave_type","bands_direction","rings_direction","wave_profile") if hasattr(n,k)}
        # Only simple data on sockets is required. Never include file paths.
        inputs={}
        for s in n.inputs:
            if s.is_linked:
                inputs[s.identifier]=[[a.from_node.name,a.from_socket.identifier] for a in s.links]
            elif hasattr(s,'default_value') and s.type in ('FLOAT','VALUE','RGBA','INT','BOOLEAN','VECTOR','STRING','ROTATION','MATRIX'):
                inputs[s.identifier]=atom(s.default_value)
        if hasattr(n,"color_ramp"):
            ramp=n.color_ramp
            settings["ramp"]=(ramp.interpolation,ramp.hue_interpolation,ramp.color_mode)
            settings["colors"]=[(atom(e.position),atom(e.color)) for e in ramp.elements]
        result[n.name]=(settings,inputs)
    return digest(result)

def subjects():
    sc=bpy.context.scene
    sc.frame_set(1)
    bpy.context.view_layer.update()
    graph=bpy.context.evaluated_depsgraph_get()
    groups={};shaders={}
    for group in sc.collection.children_recursive:
        code=group.name[:2]
        if code not in {"02","03","05","08","09","11","12","13","15","41"}:continue
        for ob in group.objects:
            if ob.type=="CAMERA":
                d=ob.data
                groups.setdefault('cameras',{})[ob.name]=digest([atom(ob.matrix_world),d.type,atom(d.lens),
                    atom(d.shift_x),atom(d.shift_y),atom(d.sensor_width),d.sensor_fit,atom(d.clip_start),atom(d.clip_end),
                    d.dof.use_dof,atom(d.dof.focus_distance),atom(d.dof.aperture_fstop),d.dof.aperture_blades,
                    d.dof.focus_object.name if d.dof.focus_object else None])
                continue
            if ob.type not in ("MESH","CURVE","FONT"): continue
            key=group.name
            slots=[]
            for s in ob.material_slots:
                if s.material is None:
                    slots.append(None);continue
                name=s.material.name
                slots.append(name)
                if name not in shaders: shaders[name]=shader(s.material)
            extra=[]
            if ob.name.startswith("Tyre "):
                for name in ("Protected sipes","Pressed lettering bed"):
                    attr=ob.data.attributes.get(name)
                    if attr is None: extra.append(None);continue
                    a=np.empty(len(attr.data),dtype="<f4")
                    attr.data.foreach_get("value",a)
                    extra.append(hashlib.sha256(a.tobytes()).hexdigest())
                    if not np.all(np.isfinite(a)) or min(a)<0.0 or max(a)>1.0:
                        raise ValueError("Invalid mould attribute")
            base=evaluate(ob,graph)
            groups.setdefault(key,{})[ob.name]=digest([base,slots,extra,group.hide_render,ob.parent.name if ob.parent else None])
    groups["materials"]=shaders
    return groups

def collect():
    parts=read_previous["collect"]()
    measured=subjects()
    return dict(parts=parts,objects=measured)

if __name__=="__main__":
    output=Path(sys.argv[sys.argv.index("--")+1])
    data=collect()
    with output.open("x",encoding="utf-8") as f:json.dump(data,f,indent=2,sort_keys=True,ensure_ascii=False,allow_nan=False)
    print("READ", {k:len(v) for k,v in data["objects"].items()})
