# Phantom VIII Series II · Parade

[![石墨色幻影，草地实拍机位](images/daylight.jpg)](images/daylight.jpg)

[下载摄影棚模型](Phantom_Parade.blend)　·　[四门巡游](Phantom_VIII_daylight.mp4)　·　[复算轮区读数](review.py)　·　[文件校验值](SHA256SUMS)

这辆 2022 年改款幻影采用标准轴距、左舵、四座和黑色配酒红色的内饰。座椅轮廓、仪表、门内饰及轮胎表面按照片推定。车型、材料和光照均为独立建模研究，未经原厂测绘或认证。

## 后排看哪里

[![后排灯光研究，远门和坐垫边缘留有亮带](images/portrait.jpg)](images/portrait.jpg)

打开[原厂后排图 P90462865](https://newsroom.rolls-roycemotorcars.com/asset/9cd363c0-e40d-4370-b297-ffe4acf3835a/P90462865_highRes_rolls-royce-phantom-)，先看肩部横垫怎样过渡到两片酒红色皮面，再看头枕滚边、扶手底部的支承和座形开关。上图使用同一辆车另设灯位。原厂照片的近侧车门占画面更大，座面、头枕和窗外透色也有差别。

| 从门口看 | 近看缝线和控制 |
| --- | --- |
| [![P1 右侧开门](images/saloon-match.jpg)](images/saloon-match.jpg) | [![滚边、双道坐垫面料与针脚](images/leather.jpg)](images/leather.jpg) |
| [左侧开门与星空顶](images/lounge.jpg) · [摄影棚右侧开门](images/studio-rear.jpg) | [中央扶手](images/armrest.jpg) · [座椅与锁舌](images/belt.jpg) |
| [![车门、扶手与声网](images/front-door.jpg)](images/front-door.jpg) | [![实孔声网与金属饰边](images/speaker.jpg)](images/speaker.jpg) |

前门与后门的铰链方向相反。把门放回闭合位置，从车头向后核对小高音网、大声网和内拉手，开关靠各自的铰链端。8 面声网共 3,600 个贯通孔。13 个开度样本检查了选定的相交对，另逐帧复核门内件与铰链随动。表现用的间隙没有经过实车载荷验证。

## 驾驶位与 The Gallery

[![驾驶位、三联表和方向盘](images/cockpit.jpg)](images/cockpit.jpg)

| 左舵仪表与中控 | 表盘与镶嵌 |
| --- | --- |
| [![三联表](images/dials.jpg)](images/dials.jpg) | [![时钟和折面](images/clock.jpg)](images/clock.jpg) |
| [全台日光，方向盘左侧有强光](images/fascia.jpg) · [摄影棚全台](images/studio-fascia.jpg) | [仪表与木饰](images/dash.jpg) · [机械时钟](images/clock.jpg) |
| [![风口与控制旋钮](images/climate.jpg)](images/climate.jpg) | [![六边格与金属折面](images/gallery.jpg)](images/gallery.jpg) |

采用公里制。仪表内容固定，时钟指向 10:10。四个出风口有后腔和独立叶片。副驾装饰面包含 94 个完整和 33 个边界单元，合计 381 个折面。[放大折面检查反光](images/folds.jpg)。参考[原厂画廊](https://newsroom.rolls-roycemotorcars.com/asset/d19b429b-9893-4380-8a16-53f25ecd5b5f/P90462869_highRes_rolls-royce-phantom-)和[时钟](https://newsroom.rolls-roycemotorcars.com/asset/1f61d228-2c13-4d3b-8728-ec50c994b070/P90462870_highRes_rolls-royce-phantom-)的局部结构，仪表台保留左舵布局。镶嵌纹样属于本次选定的设计。

## 同一机位的五处变化

| 前胎与轮圈 | 后胎与轮心盖 |
| --- | --- |
| [![前胎、辋面和轮拱](images/wheel.jpg)](images/wheel.jpg) | [![后轮下段](images/rear-wheel.jpg)](images/rear-wheel.jpg) |
| [![胎侧文字与肩部花纹](images/tyre.jpg)](images/tyre.jpg) | [![中央标志与金属反射](images/hub-detail.jpg)](images/hub-detail.jpg) |
| [摄影棚胎侧全标](images/studio-tyre.jpg) | [摄影棚盖面](images/studio-hub.jpg) |

四条胎体保留上版 558,096 个顶点的位置。前胎重新划分了 4,690 个面的材质，后胎独立调整侧壁。轮心使用分开的金属、暗色漆碗、嵌线和字面材质。[原厂轮圈图](https://newsroom.rolls-roycemotorcars.com/asset/62b09496-1741-44da-b560-d07f6bcd978f/P90462861_highRes_rolls-royce-phantom-)用于判断高光走向。实拍数值均来自同一幅 4810 × 2743 外观参考，整车 D1 复拍固定了机位、曝光和渲染参数。

| 测区 | Contour | Touring | Parade | 本轮处理 |
| --- | ---: | ---: | ---: | --- |
| 前轮上段 | 9.85 | 11.09 | 8.78 | 把胎面沟纹与凸起的反光分开，检查轮拱投影 |
| 前轮胎肩 | 6.65 | 7.34 | 2.70 | 调整连续肩带、沟槽和斜视方向的明暗 |
| 前侧胎壁 | 7.32 | 12.07 | 0.62 | 分开处理模压肋条、平滑橡胶和浮字底色 |
| 后轮下段 | 5.67 | 13.92 | 4.68 | 独立检查宽后胎近地返光，保留接地外形 |
| 轮心盖 | 3.67 | 4.39 | 2.20 | 分开调整抛光方向、刻字高光、漆碗和外环 |

表中数字为显示亮度码值的偏差，越低越接近该照片。橡胶分区分别计算第 10、50、90 百分位的绝对误差，再取均值。四类金属各分十二个扇区，先求各区的中位亮度绝对误差，再取其中位数。两类沿用各自的历史亮度权重，没有合并评分。

前胎 12 区、后胎 4 区、金属 4 区全部好于前两版。另查 34 处车身和环境，21 处优于 Touring，13 处略差，均优于更早的 Daylight 与 Contour。增加的最大一处是围栏的 RGB 中位数距离，约 0.083。34 处还包括亮度分位和高亮占比，单位不同。另取车身 34 个位置标志点复核投影。在 4810 × 2743 的原画面中，距离实拍标注的中位数为 55.7 像素，最大为 157.5 像素。这组几何标志点和上面的 34 个颜色测区独立。调参和观察使用同一参考图，投影误差包含机位和建模差异，不能换算成实车的毫米公差。

## 和 Touring 同机位对照

两版的镜头、曝光、手动门角、分辨率与采样上限一致。点图看全尺寸。先看后排从三道窄面改为两道宽面、控制件和声网的左右位置，再看胎侧前片与胎肩的明暗。第三行对照表盘、显示屏和方向盘按键。

| Touring | Parade |
| --- | --- |
| [![上版后排](../phantom-touring/images/lounge.jpg)](../phantom-touring/images/lounge.jpg) | [![本版后排](images/lounge.jpg)](images/lounge.jpg) |
| [![上版前轮](../phantom-touring/images/wheel.jpg)](../phantom-touring/images/wheel.jpg) | [![本版前轮](images/wheel.jpg)](images/wheel.jpg) |
| [![上版驾驶位](../phantom-touring/images/cockpit.jpg)](../phantom-touring/images/cockpit.jpg) | [![本版驾驶位](images/cockpit.jpg)](images/cockpit.jpg) |

## 使用模型与回放

| 日光场景 | 摄影棚场景 |
| --- | --- |
| [![日光](images/profile.jpg)](images/profile.jpg) | [![影棚](images/studio.jpg)](images/studio.jpg) |
| [四门全开](images/coach.jpg) · [座舱侧视](images/salon.jpg) · [车尾拼缝](images/rear.jpg) · [灯组](images/lamp.jpg) | [P1 后排](images/studio-rear.jpg) · [P9 仪表台](images/studio-fascia.jpg) |

**直接打开**　用 Blender 4.5.18 LTS 打开 [Phantom_Parade.blend](Phantom_Parade.blend)。摄影棚副本已内置 [Greg Zaal 的 Cloudy Vondelpark](https://polyhaven.com/a/cloudy_vondelpark) 环境光，授权为 [CC0](https://polyhaven.com/license)。它可以离线打开。日光视频和 25 幅日光图使用完整场地，图册保存全尺寸 JPEG。未分发原始场地、用户照片和原厂图片。

**四门与相机**　在第 1 帧选中 `Coach doors | Controls`。FL、FR、RL、RR 分别对应左前、右前、左后、右后。先将四项归零再播放第 1–192 帧。看全车选 D2，看四门全开选 D3 第 96 帧，前门打开 65°，后门反向打开 68°。D6 用于 24 帧/秒的环绕，日光成片为 1920 × 1080、8 秒、无声。播放工程时的视口速度取决于机器性能。

**轮组和座舱**　切换相机不会自动切换车门角度、灯光、曝光和画幅。建议用[机位表](../../modeling/touring/parade/views.json)和[摄影脚本](../../modeling/touring/parade/stills.py)重拍。从仓库根执行下列命令。将输出指向新目录，已有同名文件仅在摘要与参数匹配时复用。

```bash
blender -b --factory-startup --offline-mode -Y studies/phantom-parade/Phantom_Parade.blend --python-exit-code 1 -P modeling/touring/parade/stills.py -- ../parade-shots wheel tread hub_detail rear_wheel saloon_match fascia
blender -b --factory-startup --offline-mode -Y studies/phantom-parade/Phantom_Parade.blend --python-exit-code 1 -P studies/phantom-parade/portrait.py -- ../rear-light
```

第一条按设备可用性选择 OptiX 或 CPU。可加 `--quick` 看构图，或加 `--cpu`。第二条新建 `Portrait.blend`，打开后按 F12 可看独立的后排柔光布置。P11 相机和两扇右门的开度只保存在这个副本中。保留灯光与车门控制，方便在 Blender 里调整。

**复算读数**　下列命令使用 [20 个分区的统计量](readings.json)，支持 Python 3.10 及以上。安装 LangGraph 后使用图执行器。第一条回放 Touring 的 5 个问题，第二条查看当前所有轮区，第三条列出[车身和环境的 34 处数值](exterior.json)，同时保留四版基准。

```bash
python3 -IB studies/phantom-parade/review.py --previous
python3 -IB studies/phantom-parade/review.py --all
python3 -IB studies/phantom-parade/review.py --body
```

[建模检查](../../modeling/README.md)把返工方法和复拍视角绑定到零件。公开回放只有统计量，修完五处后返回 `collect` 并等待整车证据。完整日光验收另外核对原图、旧版、材质、几何、动画与逐帧记录。另有[上版范围与读数](../phantom-touring/README.md)。

## 如何区分实拍中的不同配置

[劳斯莱斯 2022 年发布资料](https://newsroom.rolls-roycemotorcars.com/rolls-royce-phantom-a-new-expression)提供 Series II 的原厂角度。[Chicago Motor Cars 的 2023 年款实车相册](https://www.chicagomotorcars.com/2023-rolls-royce-phantom-bespoke-interior-audio-rear-theatre-shooting-star-headliner-msrp-688k-c-11597/)用于核对左舵座舱、前后门和操作件顺序。按 [NICB 车型识别手册第 94 页](https://www.nicb.org/sites/default/files/2023-06/2023%20Passenger%20Vehicle%20Identification%20Manual.pdf#page=96)区分标准轴距 TT6C 与加长版 TT8C。没有把分属不同车辆的颜色、屏幕状态和选装配置当作同一辆实车的完整记录。
