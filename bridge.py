"""CPU-only Blender → local ComfyUI → packed, standalone Blender image preview."""
import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import fcntl
import hashlib
import json
import os
from pathlib import Path
import shutil
import signal
import socket
import subprocess
import sys
import tempfile
import time

import numpy as np
from PIL import Image
import psutil
import requests

from png_clean import copy_clean

ROOT = Path(__file__).resolve().parent
OUT = ROOT/"checks"
COMFY = Path(os.environ.get("COMFYUI_DIR",ROOT/"ComfyUI")).expanduser().resolve()/"main.py"
DEFAULT = ROOT/"examples/p30w/source.png"
BLENDER = os.environ.get("BLENDER_BIN") or shutil.which("blender") or str(Path.home()/".local/bin/blender")
HOST = "127.0.0.1"

def check(ok,why):
    if not ok: raise RuntimeError(why)

def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()

def dump(path,data):
    path.write_text(json.dumps(data,indent=2,ensure_ascii=False)+"\n",encoding="utf-8")

def isolated_env(w):
    env=dict(PATH=os.environ["PATH"],LC_ALL="C.UTF-8",HOME=str(w),TMPDIR=str(w),
        PYTHONDONTWRITEBYTECODE="1",PYTHONNOUSERSITE="1",CUDA_VISIBLE_DEVICES="",
        HF_HUB_OFFLINE="1",TRANSFORMERS_OFFLINE="1",HF_HUB_DISABLE_TELEMETRY="1",
        OMP_NUM_THREADS="4",OPENBLAS_NUM_THREADS="2")
    for key in ("XDG_CONFIG_HOME","XDG_DATA_HOME","XDG_CACHE_HOME","BLENDER_USER_CONFIG","TORCH_HOME","HF_HOME"):
        env[key]=str(w/key)
    return env

def blender(w,action,source=None):
    cmd=[BLENDER,"-b","--offline-mode","--factory-startup","--disable-autoexec","-t","8","--python-exit-code","1"]
    if source: cmd.append(str(source))
    cmd+=["-P",str(ROOT/"blender_stage.py"),"--",action]
    p=subprocess.run(cmd,cwd=w,env=isolated_env(w),stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                     text=True,timeout=240)
    check(p.returncode==0,p.stdout[-2200:])
    line=next(x for x in p.stdout.splitlines() if x.startswith("BLENDER_CHECK "))
    return json.loads(line.split(" ",1)[1])

@contextmanager
def server(w,info):
    # Kernel-chosen port. Only connect to a listener owned by this subprocess.
    base=w/"comfy"
    base.mkdir()
    flags=["--listen",HOST,"--port","0","--base-directory",str(base),"--database-url","sqlite:///:memory:",
           "--offline","--disable-all-custom-nodes","--disable-partner-nodes","--disable-auto-launch",
           "--disable-assets","--disable-metadata","--cpu"]
    with (w/"server.log").open("w") as log:
        p=subprocess.Popen([sys.executable,"-Bs",str(COMFY),*flags],cwd=w,env=isolated_env(w),
                           stdout=log,stderr=subprocess.STDOUT,start_new_session=True)
        port=None
        try:
            proc=psutil.Process(p.pid)
            deadline=time.monotonic()+100
            while time.monotonic()<deadline:
                if p.poll() is not None: break
                owned=[c for c in proc.net_connections(kind="tcp4")
                       if c.status==psutil.CONN_LISTEN and c.laddr.ip==HOST]
                if len(owned)==1:
                    port=owned[0].laddr.port
                    break
                time.sleep(.2)
            check(port is not None,"临时服务未就绪\n"+(w/"server.log").read_text()[-2000:])
            info.update(host=HOST,port=port,pid=p.pid,port_owner_verified=True,offline=True,
                        custom_nodes_disabled=True,partner_nodes_disabled=True)
            with requests.Session() as http:
                http.trust_env=False
                def api(method,path,**kwargs):
                    check(p.poll() is None,"临时服务意外退出")
                    r=http.request(method,f"http://{HOST}:{port}/{path}",allow_redirects=False,timeout=20,**kwargs)
                    if r.status_code!=200: raise RuntimeError(path+" "+str(r.status_code)+" "+r.text[:500])
                    return r
                yield api
        finally:
            if p.poll() is None:
                p.terminate()
                try: p.wait(timeout=12)
                except subprocess.TimeoutExpired:
                    p.kill()
                    p.wait(timeout=8)
            info["stopped"]=p.poll() is not None
            if port is not None:
                with socket.socket() as sock:
                    sock.settimeout(.4)
                    info["port_released"]=sock.connect_ex((HOST,port))!=0
                check(info["port_released"],"端口未关闭")

def transfer(w,info,size):
    width,height=[v//2 for v in size]
    with server(w,info) as api:
        stats=api("GET","system_stats").json()
        info.update(device=stats["devices"][0]["type"],version=stats["system"]["comfyui_version"])
        check(info["device"]=="cpu","设备不是 CPU")
        src=w/"source.png"
        upload=api("POST","upload/image",files={"image":("source.png",src.read_bytes(),"image/png")}).json()
        check(upload["name"]==src.name and not upload.get("subfolder") and upload["type"]=="input","上传回执不符")
        sent=sha(w/"comfy/input/source.png")
        check(sent==sha(src),"上传前后图像摘要不符")
        graph={
            "1":{"class_type":"LoadImage","inputs":{"image":src.name}},
            "2":{"class_type":"ImageScale","inputs":{"image":["1",0],"width":width,"height":height,
                 "crop":"disabled","upscale_method":"area"}},
            "3":{"class_type":"SaveImage","inputs":{"images":["2",0],"filename_prefix":"preview"}}
        }
        dump(w/"workflow.json",graph)
        answer=api("POST","prompt",json={"prompt":graph}).json()
        pid=answer["prompt_id"]
        deadline=time.monotonic()+60
        while time.monotonic()<deadline:
            job=api("GET","history/"+pid).json().get(pid)
            if job: break
            time.sleep(.15)
        else: raise TimeoutError(pid)
        status=job["status"]
        check(status["completed"] and status["status_str"]=="success",str(status)[:1200])
        result=job["outputs"]["3"]["images"][0]
        check(result["type"]=="output" and not result["subfolder"],"输出类型不符")
        dst=w/"returned.png"
        dst.write_bytes(api("GET","view",params=result).content)
        check(sha(dst)==sha(w/"comfy/output"/result["filename"]),"下载与服务输出不一致")
        return dict(prompt_id=pid,status=status["status_str"],uploaded_sha256=sent,downloaded_sha256=sha(dst),
                    output=result["filename"],nodes=[n["class_type"] for n in graph.values()])

def verify_pixels(w):
    # Read only. Compare all RGB samples to independent 2×2 area means.
    with Image.open(w/"source.png") as a, Image.open(w/"returned.png") as b:
        check(a.format==b.format=="PNG" and a.mode==b.mode=="RGB","图像格式不符")
        x,y=np.asarray(a,dtype=np.float64),np.asarray(b,dtype=np.float64)
        h,width,_=y.shape
        check(x.shape==(2*h,2*width,3) and np.ptp(y)>0,"图像为空或尺寸错误")
        error=float(np.abs(x.reshape(h,2,width,2,3).mean(axis=(1,3))-y).max())
        check(error<=1,"面积均值误差超过 1 个色阶")
        return error

def run(src):
    check(src.suffix.lower() in {".blend",".png"} and src.is_file(),f"请指定有效的 .blend 或 .png 文件 {src}")
    check(src.parent!=OUT,"请将源工程放在 checks 以外")
    check(COMFY.is_file(),"请将 COMFYUI_DIR 指向含 main.py 的 ComfyUI 根目录")
    OUT.mkdir(exist_ok=True)
    lock=os.open(OUT,os.O_RDONLY|os.O_DIRECTORY)
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    start=time.monotonic()
    data=dict(started_utc=datetime.now(timezone.utc).isoformat(),ai_inference=False,server={},
              source=dict(path=str(src),sha256=sha(src)))
    with tempfile.TemporaryDirectory(prefix="blender-agent-") as tmp:
        w=Path(tmp)
        if src.suffix.lower()==".blend":
            print("1/3  Blender · CPU 小样",flush=True)
            data["render"]=blender(w,"render",src)
            copy_clean(w/"source.png",w/"source.png")
        else:
            print("1/3  读取本地 RGB 图片",flush=True)
            copy_clean(src,w/"source.png")
            with Image.open(w/"source.png") as image:
                check(image.mode=="RGB" and all(4<=x<=4096 and x%2==0 for x in image.size),
                      "需要宽高均为偶数且在 4–4096 范围内的 RGB PNG")
                image.verify()
                data["render"]=dict(mode="png",size=list(image.size))
        print("2/3  ComfyUI · 仅本机上传、缩图、回传",flush=True)
        data["comfy"]=transfer(w,data["server"],data["render"]["size"])
        data["area_scale_max_error"]=verify_pixels(w)
        print("3/3  Blender · 打包并重新打开预览",flush=True)
        blender(w,"pack")
        (w/"returned.png").rename(w/"stored.png")
        data["preview"]=readback=blender(w,"readback",w/"preview.blend")
        check(readback["packed_sha256"]==sha(w/"stored.png") and readback["image_editor"]
              and readback["scene_objects"]==0 and readback["size"]==[v//2 for v in data["render"]["size"]],
              "预览图回读失败")
        (w/"stored.png").rename(w/"returned.png")
        data["source"]["after_sha256"]=sha(src)
        check(data["source"]["sha256"]==data["source"]["after_sha256"],"源工程发生变化")
        data["files"]={}
        for name in ("source.png","returned.png","workflow.json","preview.blend"):
            data["files"][name]=sha(w/name)
            with tempfile.NamedTemporaryFile(dir=OUT,delete=False) as tmpfile:
                with (w/name).open("rb") as item:
                    shutil.copyfileobj(item,tmpfile)
            os.replace(tmpfile.name,OUT/name)
    data["server"]["temporary_directory_removed"]=not w.exists()
    data.update(status="passed",elapsed_s=round(time.monotonic()-start,3))
    with tempfile.NamedTemporaryFile(mode="w",encoding="utf-8",dir=OUT,delete=False) as h:
        json.dump(data,h,indent=2,ensure_ascii=False)
        h.write("\n")
    os.replace(h.name,OUT/"result.json")
    os.close(lock)
    print(OUT/"preview.blend")
    print(OUT/"result.json")

if __name__=="__main__":
    parser=argparse.ArgumentParser(description="本机 Blender 与 ComfyUI 缩图往返，无 AI 推理")
    parser.add_argument("scene",type=Path,nargs="?",default=DEFAULT)
    args=parser.parse_args()
    def interrupt(*_):
        raise KeyboardInterrupt
    signal.signal(signal.SIGTERM,interrupt)
    run(args.scene.resolve())
