"""本目录或其他目录运行 python3 结果页.py。只读求解结果，生成可离线打开的 HTML。"""
import csv
import itertools
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parent
OUT = ROOT / "仿真结果.html"
# 元素质量与 chem/run.py 保持一致。results 各矿物栏是整种矿物的质量。
CU, O, OH, CO3, CL = 63.546, 15.999, 17.007, 60.008, 35.45
MINERALS = {
    "Tenorite": ("黑铜矿", "CuO", 1, O),
    "Malachite": ("孔雀石", "Cu₂(OH)₂CO₃", 2, 2*OH + CO3),
    "Atacamite": ("氯铜矿", "Cu₂(OH)₃Cl", 2, 3*OH + CL),
    "Azurite": ("蓝铜矿", "Cu₃(OH)₂(CO₃)₂", 3, 2*OH + 2*CO3),
    "Cuprite": ("赤铜矿", "Cu₂O", 2, O),
    "Nantokite": ("氯化亚铜", "CuCl", 1, CL),
    "Cu(OH)2": ("氢氧化铜", "Cu(OH)₂", 1, 2*OH),
    "CuCO3": ("碳酸铜", "CuCO₃", 1, CO3),
    "Melanothallite": ("氯化铜", "CuCl₂", 1, 2*CL),
}
GRID = set(itertools.product([0.01, 0.1, 1], [0.1, 1, 10, 100], [0.00042, 0.01]))
TAGS = ("base", "day", "charge")


def read_csv(name):
    with (ROOT / name).open(encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def number(row, key):
    v = float(row[key])
    if not math.isfinite(v):
        raise ValueError(f"{key} 非有限数")
    return v


def chemistry():
    cases, seen, ids = [], set(), set()
    for row in read_csv("chem/results.csv"):
        cid = row["case_id"]
        key = tuple(number(row, k) for k in ("j_uA_cm2", "NaCl_mmol_kgw", "pCO2_atm"))
        if key in seen or cid in ids or not cid or key not in GRID:
            raise ValueError(f"工况重复或超出预定范围 {cid} {key}")
        seen.add(key)
        ids.add(cid)
        phases = []
        for source, (name, formula, n, rest) in MINERALS.items():
            mass = number(row, source + "_ug_cm2")
            if mass < 0:
                raise ValueError(f"固相质量为负 {cid} {name}")
            if mass:
                phases.append(dict(name=name, formula=formula, mass=mass, cu=mass*n*CU/(n*CU+rest)))
        phases.sort(key=lambda item: item["cu"], reverse=True)
        feed, aq, solid, pct = [number(row, k) for k in
            ("Cu_feed_ug_cm2", "Cu_aq_ug_cm2", "Cu_solid_ug_cm2", "Cu_solid_pct")]
        if (min(aq, solid) < 0 or feed <= 0 or not 0 <= pct <= 100 or
                not math.isclose(feed, key[0]*86400*CU/(2*96485.33212331002), rel_tol=1e-8) or
                not math.isclose(feed, aq+solid, rel_tol=1e-8) or
                not math.isclose(solid, sum(x["cu"] for x in phases), rel_tol=1e-8, abs_tol=1e-10) or
                not math.isclose(pct, 100*solid/feed, abs_tol=1e-8)):
            raise ValueError(f"铜收支或剂量不符 {cid}")
        cases.append(dict(id=cid, j=key[0], salt=key[1], gas=round(key[2]*1e6),
                          ph=number(row, "pH"), feed=feed, aq=aq, solid=solid, pct=pct,
                          total=number(row, "Cu_aq_umol_kgw"), free=number(row, "free_Cu2_umol_kgw"),
                          loss_nm=(aq+solid)*10/8.94, phases=phases))
    if seen != GRID:
        raise ValueError(f"缺少化学工况 {GRID - seen}")
    return cases


def mechanics():
    selected = {}
    keys = "elements dofs loss_um load_N reaction_N free_residual top_center_um bottom_center_um max_vm_MPa v99_vm_MPa".split()
    for row in read_csv("mechanics/summary.csv"):
        tag = row["tag"]
        if tag not in TAGS:
            continue
        if tag in selected:
            raise ValueError(f"重复的力学工况 {tag}")
        result = {k: number(row, k) for k in keys}
        if not math.isclose(result["load_N"], 100, abs_tol=1e-5):
            raise ValueError(f"与声明载荷 100 N 不符 {tag}")
        selected[tag] = result
    if set(selected) != set(TAGS):
        raise ValueError(f"缺少力学工况 {set(TAGS) - set(selected)}，请在求解完毕后重试")
    return [selected[t] for t in TAGS]


PAGE = r"""<!doctype html>
<html lang="zh-CN" data-type="software">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="page-type" content="software"><meta name="site-kind" content="software">
<title>铜章的腐蚀与力学 · 日轮纹铜章</title>
<meta name="description" content="切换 24 组含铜水层平衡工况，对照 100 N 中心加载下三种减薄条件的有限元结果。">
<style>
:root{--ink:#183d3a;--deep:#113e3b;--muted:#526662;--paper:#f6f4ed;--card:#fffef9;--hair:#cfd6cd;--cu:#90472d;--aqua:#407a91;--solid:#ad6641;--num:'DejaVu Sans Mono',Consolas,monospace}
*{box-sizing:border-box}body{margin:0;color:var(--ink);background:var(--paper);font:16px/1.65 system-ui,'PingFang SC','Microsoft YaHei',sans-serif;font-variant-numeric:tabular-nums}
main,header,footer{width:min(1120px,92%);margin:auto}
a{color:inherit;text-decoration:underline;text-decoration-color:#879d92;text-underline-offset:5px}a:hover{color:var(--cu);text-decoration-color:currentColor}
header,nav,.line,.barhead,.head,footer{display:flex;align-items:center;justify-content:space-between;gap:12px}
header{border-bottom:1px solid var(--hair);padding:12px 0}header strong{letter-spacing:.08em}
nav{gap:clamp(14px,3vw,38px);font-size:14px}nav a,footer a,.links a{display:inline-flex;align-items:center;min-height:44px}
main{padding:clamp(26px,4vw,54px) 0 0}section{scroll-margin:15px;margin-bottom:clamp(36px,5vw,68px)}
h1,h2,h3,p,dl,dd{margin:0}h1,h2{font-family:'Songti SC','Noto Serif CJK SC','SimSun',serif;line-height:1.24}
h1{font-size:clamp(28px,4.2vw,48px);letter-spacing:.025em}h2{font-size:clamp(23px,3vw,32px)}
h3{font-size:17px}.intro{color:var(--muted);margin:10px 0 30px;max-width:46em}
.head{justify-content:flex-start;margin-bottom:16px}.index{font:600 16px var(--num);color:var(--cu);border-top:2px solid;padding-top:4px}
.box{background:var(--card);border:1px solid var(--hair);border-radius:12px;overflow:hidden}
.grid{display:grid;grid-template-columns:minmax(325px,37%) minmax(0,1fr)}
form,.reading,.terms{padding:clamp(18px,2.6vw,32px)}form{border-right:1px solid var(--hair)}
button,summary,label{cursor:pointer}button{font:inherit;font-size:14px;background:none;color:var(--cu);padding:0 6px;min-height:44px;border:none;text-decoration:underline;text-underline-offset:4px}button:hover{background:#f4ede2}button:active{transform:translateY(1px)}
fieldset{border:none;min-width:0;margin:14px 0 0;padding:0}legend{padding:0;font-size:15px;font-weight:600}legend small{font-weight:400}
.choices{display:flex;gap:5px;margin-top:7px}.choices label{flex:1;position:relative}.choices span{border:1px solid var(--hair);display:grid;place-items:center;font:15px var(--num);border-radius:6px;min-height:44px}
.choices input{position:absolute;opacity:0;inset:0;cursor:pointer;width:100%;height:100%;margin:0}
.choices input:hover+span{border-color:var(--cu)}.choices input:checked+span{background:var(--deep);color:white;border-color:var(--deep)}
:focus-visible,.choices input:focus-visible+span{outline:3px solid #c67e39;outline-offset:2px}
small,.note,.facts,.fine,footer{color:var(--muted);font-size:14px}.facts{margin-top:20px;border-top:1px solid var(--hair);padding-top:14px}.note{margin-top:8px}
.preview{display:flex;gap:10px;flex-wrap:wrap;margin-top:6px}.preview button{padding-inline:2px}
.reading{background:var(--deep);color:#fffef7}.reading small{color:#c0d7d0}.reading .line{flex-wrap:wrap}
code{font:12px var(--num);color:#c0d7d0}
.lead{display:grid;grid-template-columns:1fr 1fr;gap:16px;margin:15px 0 10px}
.lead strong{display:block;font:600 clamp(27px,3.4vw,39px)/1.45 'Songti SC','Noto Serif CJK SC',serif}
.lead #ph{font-family:var(--num);font-weight:400}.lead #primary{color:#f7c596}
.reading p{font-size:14px;color:#d4e4df}
.sheet{padding:18px clamp(18px,2.6vw,32px) 22px}
.barhead{font-size:14px;flex-wrap:wrap;gap:4px}
.barhead b::before,.barhead span::before{display:inline-block;content:'';width:9px;height:9px;background:var(--solid);margin-right:6px}.barhead span::before{background:var(--aqua)}
.strip{background:var(--aqua);height:12px;margin:8px 0 14px;border-radius:2px;overflow:hidden}.strip i{display:block;background:var(--solid);height:100%;transition:width .2s ease}
dl{display:grid;grid-template-columns:repeat(3,1fr);gap:16px}dt{font-size:14px;color:var(--muted)}
dd{font:clamp(16px,2.1vw,22px)/1.55 var(--num)}.unit{font-size:13px;color:var(--muted)}
table{width:100%;border-collapse:collapse;text-align:right;line-height:1.45;font-size:15px}
th,td{padding:10px 8px;border-bottom:1px solid var(--hair)}th{font-weight:500}
th:first-child{text-align:left;padding-left:0}td:last-child,th:last-child{padding-right:0}td{font-family:var(--num)}
thead th{font-size:14px;color:var(--muted)}.sheet table{margin-top:6px}.sheet th small{display:block;font-size:12px}
#phases th{font-weight:600}#phases th small{font-weight:400}
#phases .none{text-align:left;font-family:inherit;font-size:14px;line-height:1.6;color:var(--muted)}
.bridge{border-left:3px solid var(--cu);margin-top:19px;padding-left:16px;max-width:66em;font-size:15px}
.bridge b,.terms strong{white-space:nowrap;color:var(--cu)}.mechanical .terms{background:#e6ebe4;display:grid;grid-template-columns:minmax(260px,.9fr) 1fr;gap:32px;align-items:center}
.terms p{margin-top:6px;font-size:15px}.terms strong{color:var(--cu);font-size:22px}
.result{padding:clamp(16px,2.6vw,32px)}.result table{margin-top:12px;table-layout:fixed}.result table th:first-child{width:32%}
.result thead th{background:#f1f2eb;color:var(--ink);padding:10px 12px}.result th,.result td{padding:10px 12px}.result table th:first-child{text-align:left}
.result .key{font-weight:600;color:var(--cu)}.result tr:last-child>*{border-bottom:none}
.result .note{margin-top:16px}details{margin-top:12px}summary{font-size:15px;color:var(--cu);min-height:44px;display:list-item;padding-block:9px}
.map{display:block;border-top:1px solid var(--hair);padding:12px}.map[hidden]{display:none}.map img{width:100%;height:auto;display:block}
.links{display:flex;flex-wrap:wrap;gap:4px 30px}.links a{font-weight:500}
footer{border-top:1px solid var(--hair);padding:14px 0 26px;flex-wrap:wrap}.skip{position:absolute;left:12px;top:-100px}.skip:focus{top:10px;background:white;padding:10px;z-index:2}
@media(max-width:830px){
.grid{grid-template-columns:1fr}form{border:none;border-bottom:1px solid var(--hair)}
.controls{display:grid;grid-template-columns:repeat(3,1fr);gap:14px}
.mechanical .terms{grid-template-columns:1fr;gap:10px}
}
@media(max-width:690px){
.controls{display:block}.facts{margin-top:16px}header{padding:8px 0}header strong{font-size:14px}nav{font-size:13px;gap:12px}
.result table{font-size:13px}.result th,.result td,.result thead th{padding:9px 4px}.result table th:first-child{width:26%}
.result thead th{font-size:13px}.line{gap:8px}.intro{font-size:15px}.lead{margin-top:12px}
.links{gap:4px 19px}.result h3{font-size:16px}
}
@media(max-width:510px){
main,header,footer{width:93%}.result{padding:16px 11px}.result th,.result td,.result thead th{padding:10px 2px}.result table th:first-child{width:25%}.result th,.result thead th{font-size:12px}
.result td{font-size:clamp(11px,3.3vw,13px)}.sheet table{font-size:13px}.sheet th,.sheet td{padding:9px 3px}.sheet thead th{font-size:12px}
dl{gap:6px}dt,.barhead{font-size:13px}dd{font-size:clamp(14px,4.1vw,17px)}.sheet,.reading,form{padding:15px}
nav{gap:10px}header strong{letter-spacing:0}.reading .line{gap:4px}.lead{grid-template-columns:1.2fr 1fr}.note,.facts,.fine{font-size:13px}
}
@media(prefers-reduced-motion:reduce){.strip i{transition:none}}
@media print{body{background:white;font-size:11pt}main,header,footer{width:100%}nav,button,.preview,.skip,footer{display:none}section{break-inside:avoid;margin-bottom:22px}*{print-color-adjust:exact}section.mechanical{break-before:page}}
</style>
</head>
<body id="top">
<a class="skip" href="#chem">跳至化学工况</a>
<header><strong>日轮纹铜章</strong><nav aria-label="页内导航"><a href="#chem">化学平衡</a><a href="#mech">加载示例</a><a href="#files">文件</a></nav></header>
<main>
<h1>铜章的腐蚀与力学</h1>
<p class="intro">先看给定剂量的铜在水层和固相之间如何分配，再比较铜章减薄前后承受同一载荷时的变形。以下为原创模型的离线计算结果。</p>
<noscript>请启用 JavaScript 查看本地计算结果，或直接查阅页末的两份 CSV。</noscript>
<section id="chem" aria-labelledby="chem-title">
<div class="head"><span class="index">01</span><h2 id="chem-title">水层中的铜去了哪里？</h2></div>
<div class="box grid">
<form id="settings" autocomplete="off">
<div class="line"><h3>输入假设</h3><button type="button" id="reset">恢复默认值</button></div>
<div class="controls">
<fieldset><legend>电流密度 j　<small>µA/cm²</small></legend><div class="choices" id="j"></div></fieldset>
<fieldset><legend>NaCl　<small>mmol/kg 水</small></legend><div class="choices" id="salt"></div></fieldset>
<fieldset><legend>CO₂ 等效分压　<small>ppm</small></legend><div class="choices" id="gas"></div></fieldset>
</div>
<p class="facts">25 °C，面积 1 cm²，水层厚 1 mm。O₂ 分压为 0.20946 atm，CO₂ 按总压 1 atm 折算。</p>
<p class="note">假设每个铜原子转移两个电子，按给定电流密度累计 24 h 的电荷换算铜入料。24 h 仅用于设定剂量，达到平衡所需时间未知。</p>
<div class="preview"><button type="button" id="mixed">查看两种固相共存</button><button type="button" id="clear">查看无沉淀工况</button></div>
</form>
<div id="output" aria-live="polite" aria-atomic="true">
<div class="reading">
<div class="line"><h3>平衡结果</h3><code id="case"></code></div>
<div class="lead"><div><small>主要固相 · 按含铜量</small><strong id="primary"></strong></div><div><small>水层 pH</small><strong id="ph"></strong></div></div>
<p>总溶解铜 <b id="total"></b> µmol/kg 水，其中游离 Cu²⁺ 为 <b id="free"></b> µmol/kg 水。</p>
</div>
<div class="sheet">
<div class="barhead"><b id="solidShare"></b><span id="aqShare"></span></div>
<div class="strip" aria-hidden="true"><i id="solidbar"></i></div>
<dl><div><dt>铜入料</dt><dd id="feed"></dd></div><div><dt>固相中的铜</dt><dd id="solid"></dd></div><div><dt>水中溶解铜</dt><dd id="aq"></dd></div></dl>
<p class="unit">这三项均按铜元素质量计，单位为 µg/cm²。</p>
<table aria-label="平衡固相分配">
<thead><tr><th>析出固相</th><th>含铜量<small>µg/cm²</small></th><th>矿物总质量<small>µg/cm²</small></th><th>占入料铜</th></tr></thead>
<tbody id="phases"></tbody>
</table>
<p class="note">矿物总质量包含氧、氯等其他元素。分配条只表示铜的质量占比，无法据此判断表面颜色、覆盖面积或锈层纹理。</p>
</div>
</div>
</div>
<p class="bridge">按纯铜密度 8.94 g/cm³，把溶解铜和固相中的铜合计，当前入料对应正面均匀减薄 <b id="loss"></b>。电流密度由人工设定，平衡计算不预测实际腐蚀速率。</p>
</section>
<section id="mech" class="mechanical" aria-labelledby="mech-title">
<div class="head"><span class="index">02</span><h2 id="mech-title">100 N 中心加载示例</h2></div>
<div class="box">
<div class="terms">
<div><h3>载荷与约束</h3><p>夹紧铜章外圆侧壁，在正面中心半径 5 mm 的区域内施加向下分布载荷，合力 <strong>100 N</strong>。等效材料为 C11000 铜，弹性模量 115 GPa，泊松比 0.34。</p></div>
<div><h3>三组固定输入</h3><p>基准为未减薄铜章。取 1 µA/cm² 累计 24 h 的电荷为 Q，再用 365 Q 比较更大剂量。仅沿正面投影均匀扣除金属，不从纹饰推算坑深。</p><p>切换上方水层条件不会改变下表。365 倍电荷仅用于敏感性比较，不能换算成使用寿命。</p></div>
</div>
<div class="result">
<h3>三维线弹性计算结果</h3>
<table aria-label="三种减薄条件的位移、应力与反力">
<thead><tr><th>工况</th><th>基准</th><th>Q</th><th>365 Q</th></tr></thead>
<tbody id="forces"></tbody></table>
<p class="note">下挠以向下为正。等效应力取各单元中心的 von Mises 应力，P99 为按体积加权的第 99 百分位。小数位用于比较数值差异，实际精度受网格与边界假设限制。</p>
<p class="note">中网格加密至细网格后，中心下移变化 0.85%，局部应力峰值变化 10.10%。Q 对应的下挠增幅仅 0.00106%。这些结果适合比较整体变形、定位凸钮根部的高应力区，不能据此判断实物寿命或开裂。</p>
<details><summary>查看网格与求解残差</summary><table aria-label="求解检查"><thead><tr><th>工况</th><th>基准</th><th>Q</th><th>365 Q</th></tr></thead><tbody id="checks"></tbody></table></details>
</div>
<a class="map" id="map" href="mechanics/力学云图.png" target="_blank" rel="noopener"><img id="plot" alt="铜章有限元结果云图，打开原始 PNG"></a>
</div>
</section>
<section id="files" aria-labelledby="files-title">
<div class="head"><span class="index">03</span><h2 id="files-title">原始数据与工程文件</h2></div>
<div class="links">
<a href="./工程说明.md">工程说明</a><a href="chem/README.md">化学模型说明</a>
<a href="chem/results.csv">化学结果 CSV</a><a href="mechanics/summary.csv">力学结果 CSV</a>
<a href="mechanics/力学云图.png" target="_blank" rel="noopener">力学云图 PNG</a><a href="力学结果.blend">力学结果 Blender 工程</a>
</div>
<p class="fine">本页内嵌 24 组化学工况和 3 组加载结果。切换时直接读取对应数据，不做插值或在线求解。</p>
</section>
</main>
<footer><span>日轮纹铜章 · 原创练习模型</span><a href="#top">返回页首 ↑</a></footer>
<script>
'use strict';
const data=@@DATA@@;
const $=id=>document.getElementById(id);
const set=(id,value)=>{$(id).textContent=value};
const fields=['j','salt','gas'];
const defaults=[0.1,1,420];
for (const key of fields){
  const options=[...new Set(data.chem.map(x=>x[key]))].sort((a,b)=>a-b);
  for (const value of options) {
    const label=document.createElement('label'),item=document.createElement('input'),caption=document.createElement('span');
    item.type='radio';item.name=key;item.value=value;caption.textContent=String(value);
    label.append(item,caption);$(key).append(label);
  }
}
function addRow(body,title,values,extra='',highlight=false) {
  const tr=$(body).insertRow(),th=document.createElement('th');
  th.scope='row';th.textContent=title;tr.append(th);
  if(extra){const small=document.createElement('small');small.textContent=extra;th.append(small)}
  if(highlight)tr.className='key';
  for(const value of values)tr.insertCell().textContent=value;
}
function update() {
  const settings=$('settings').elements;
  const c=data.chem.find(x=>fields.every(key=>x[key]===Number(settings[key].value)));
  set('case',c.id);set('primary',c.phases.length?c.phases[0].name:'无沉淀');
  set('ph',c.ph.toFixed(3));set('total',c.total.toFixed(3));set('free',c.free.toFixed(3));
  for(const key of ['feed','solid','aq']) set(key,c[key].toFixed(4));
  set('solidShare','固相铜 '+c.pct.toFixed(2)+'%');
  set('aqShare','溶解铜 '+(100-c.pct).toFixed(2)+'%');
  $('solidbar').style.width=c.pct+'%';
  $('phases').replaceChildren();
  for(const p of c.phases) addRow('phases',p.name,[p.cu.toFixed(4),p.mass.toFixed(4),(p.cu/c.feed*100).toFixed(2)+'%'],p.formula);
  if(!c.phases.length){
    const cell=$('phases').insertRow().insertCell();cell.colSpan=4;cell.className='none';
    cell.textContent='在本组平衡条件下，全部入料铜留在水中。';
  }
  set('loss',c.loss_nm.toFixed(3)+' nm');
}
function choose(values) {
  fields.forEach((k,i)=>{$('settings').elements[k].value=String(values[i])});update();
}
$('settings').addEventListener('change',update);
$('reset').onclick=()=>choose(defaults);
$('mixed').onclick=()=>choose([0.1,100,420]);
$('clear').onclick=()=>choose([0.01,1,10000]);
choose(defaults);
for(const [key,label,precision] of [
 ['loss_um','均匀减薄量',6],['top_center_um','正面中心下挠',6],['bottom_center_um','背面中心下挠',6],
 ['v99_vm_MPa','等效应力 P99',6],['max_vm_MPa','最大等效应力',6],['reaction_N','竖向支反力',4]]){
  const unit=key.endsWith('_um')?'µm':key.endsWith('_N')?'N':'MPa';
  addRow('forces',label+' ('+unit+')',data.mech.map(x=>x[key].toFixed(precision)),'',key==='top_center_um');
}
for(const [key,label] of [['elements','六面体单元'],['dofs','自由度'],['free_residual','未约束自由度相对残差']]){
  addRow('checks',label,data.mech.map(x=>key==='free_residual'?x[key].toExponential(2):x[key].toLocaleString('zh-CN')));
}
$('plot').onerror=()=>{$('map').hidden=true};$('plot').src=$('map').getAttribute('href');
</script>
</body>
</html>
"""


def main():
    data = {"chem": chemistry(), "mech": mechanics()}
    encoded = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":")).replace("<", r"\u003c")
    OUT.write_text(PAGE.replace("@@DATA@@", encoded), encoding="utf-8")
    print(f"{OUT}  化学 {len(data['chem'])} 组，力学 {len(data['mech'])} 组")


if __name__ == "__main__":
    main()
