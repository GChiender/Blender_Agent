# Phantom VIII Series II · Touring

2022 年改款，标准轴距 3,552 mm。可编辑的 Blender 研究模型，带四扇独立车门、灯组、轮圈、座舱和 192 帧巡游镜头。外观以一张前侧实拍为对照。内饰配色、背面支承和照片未拍到的形状含设计推定。

[下载摄影棚工程](Phantom_Studio.blend)　·　[播放日光巡游](Phantom_VIII_daylight.mp4)　·　[打开 4810 × 2743 主图](images/daylight.jpg)　·　[复算实拍对照](review.py)

[![日光实渲。车漆保留天空、树木和围栏的倒影](images/daylight.jpg)](images/daylight.jpg)

## 先看两个版本

- **日光成片**采用草地、围栏、树冠和周围车辆构成反射环境。下方日光图与视频来自同一份完整场景。影片为 1920 × 1080、24 帧/秒、8 秒，无声。图册是全尺寸 JPEG，数值取自转码前的 16 位 PNG。
- **摄影棚工程**将同一辆车、车门控制和机位放入单独的弧形背景棚。它打包了用于反射的 [Cloudy Vondelpark 环境光](https://polyhaven.com/a/cloudy_vondelpark)，作者 Greg Zaal，采用 [CC0](https://polyhaven.com/license)。无需联网或安装外部插件即可打开。日光场地、私人实拍和历代源工程均未随包发布，直接按 F12 得到棚拍光线。

| 日光全车 | 摄影棚全车 |
| --- | --- |
| [![全车与草地阴影](images/profile.jpg)](images/profile.jpg) | [![弧形背景棚里的同一辆车](images/studio.jpg)](images/studio.jpg) |
| [对开门](images/coach.jpg) · [尾盖和饰条](images/rear.jpg) · [灯罩与投射单元](images/lamp.jpg) | [摄影棚开门座舱](images/studio-cabin.jpg) · [胎侧全标](images/studio-tyre.jpg) |

## 轮胎与座舱

| 轮肩和金属轮圈 | 橡胶浮字与细槽 |
| --- | --- |
| [![轮肩、接地与轮辐](images/wheel.jpg)](images/wheel.jpg) | [![胎侧的压字和接近轮圈的模具纹](images/tyre.jpg)](images/tyre.jpg) |

四胎分别检查接地、胎圈和随胎侧变形的压字。19,344 个浮字测点距模型胎壁约 0.374–0.664 mm。四轮共 52 枚轮圈嵌件，另在背面沿轮盘取样形成支承。正视、主图和轮圈近景的 81,536 条抽样视线均未直接看见背垫。支承几何和间隙用于表现装配关系，不能据此推断强度。

[![从左侧看打开的前后门和座舱](images/salon.jpg)](images/salon.jpg)

| 驾驶位 | 后排 |
| --- | --- |
| [![表盘、旋钮与方向盘](images/cockpit.jpg)](images/cockpit.jpg) | [![滚边、座垫和星光顶](images/lounge.jpg)](images/lounge.jpg) |
| [![座椅侧翼、皮面和针脚](images/leather.jpg)](images/leather.jpg) | [![扶手边线和调节开关](images/armrest.jpg)](images/armrest.jpg) |
| [安全带锁舌与座椅调节](images/belt.jpg) · [仪表与木饰](images/dash.jpg) | [扬声器网板和孔间肋](images/speaker.jpg) |

新增 508 针，另让 654 针门饰缝线贴合改过的软包。四张脚垫共 390,600 束绒毛。八块扬声器面板每块 450 个贯穿孔，每孔检查五条穿透路径并核对孔间肋。六件方向盘辐条包覆层在倒角求值后未检出严格自交。

## 使用工程

用 Blender 4.5.18 LTS 打开 [Phantom_Studio.blend](Phantom_Studio.blend)。视口中按空格可看四门动作。用场景属性的相机字段切换机位。相机切换不会自动改变画幅、曝光或车门开度。

| 想看什么 | 设置 |
| --- | --- |
| 车辆全貌 | D2，第 1 帧，车门手动值均为 0 |
| 四门同时打开 | D3，第 96 帧。前门 65°，后门反向开启 68° |
| 运动镜头 | D6，第 1–192 帧，24 帧/秒，输出改为 1920 × 1080 |
| 单独开门 | 第 1 帧选中 `Coach doors \| Controls`，在自定义属性改变 FL、FR、RL、RR。演示动作与手动角度取较大值，回看动画前四项归零 |
| 打开左侧看内饰 | D7 或 T9、T10、T12–T16，左前 65°、左后 68°，右侧关闭。开启集合 51 的视口和渲染开关以使用内饰补光 |
| 轮圈和胎侧 | T8、T11，第 1 帧，全车关闭。T8 取正方形，T11 有局部与较高的两种画幅 |

在仓库根运行下列命令。每一条都在后台读取同一份副本。输出目录可续跑，复用时核对原件、脚本、相机、渲染参数、设备类别、Blender 版本和图片摘要。更换配置时请给新目录。

```bash
blender -b --factory-startup --offline-mode -Y studies/phantom-touring/Phantom_Studio.blend --python-exit-code 1 -P modeling/touring/phantom/stills.py -- ../touring-views alternate seat sidewall
```

可加 `--quick` 生成 1200 像素宽的构图样张，或加 `--cpu` 指定 CPU。默认先尝试 OptiX，无可用设备则走 CPU。另有 `main opened rear lamp wheel tread upholstery speaker lounge cockpit belt armrest dash`，机位见 [views.json](../../modeling/touring/phantom/views.json)。

## 复算上次退步的六处

[读数文件](readings.json)只保存同一组区域的数值和位置。Python 3.10 以上可运行，不需要原始照片。安装 LangGraph 后，脚本自动使用图执行器。

```bash
python3 -IB studies/phantom-touring/review.py --previous
python3 -IB studies/phantom-touring/review.py --all
```

以各框 RGB 三通道中位数和实拍中位数的欧氏距离计，越小越接近。下表用 0–255 显示码值，保留两位小数。

| 对照区域 | Daylight | Contour | Touring | 检查方法 |
| --- | ---: | ---: | ---: | --- |
| 门把手邻域 | 2.26 | 36.14 | 1.13 | 拆开金属、凹槽与门皮，检查环境车和围挡反射 |
| 机盖 | 9.70 | 17.57 | 0.97 | 固定曝光，沿反射方向调整天空和漫射光 |
| 前灯第 3 条采样带 | 34.94 | 40.24 | 1.26 | 锁定灯罩密封边，再逐带检查曲率、净空与小字对比 |
| 风挡左上 | 19.94 | 25.01 | 4.46 | 核对云层、夹层透色、雨臂与玻璃的间隙 |
| 前侧窗 | 4.52 | 5.73 | 1.66 | 检查透景、反光与立柱边界 |
| 后侧窗 | 8.35 | 11.17 | 3.50 | 分开主车与背景车共用的玻璃材质槽 |

这六处先由 Daylight 和 Contour 两版确定。Touring 沿用 Contour 的 D1 相机、画幅、曝光和渲染器。Daylight 的曝光为 0.356，另两版为 0.418。34 个固定区域的误差均低于前两版。亮度分位数和高亮面积比各自计算，从未混合成总分。

**还有差距。** 同一张照片参与了调校。这些读数只能说明这张图的局部改善，无法验证其他角度的实车相似度。按轮圈配准后的独立细分检查，前轮 12 区里 3 区、后轮 4 区里 1 区偏差增大，轮心盖的亮度偏差中位数从 3.67 增到 4.39。车门为关键帧与铰链运动，未求解阻尼、碰撞或材料载荷。

## 让检查结果指向具体零件

[检查规则](../../modeling/lessons.json)覆盖 24 个车辆专项。图会从旧读数找出退步项，按出现问题的零件推荐复测机位。仅复算图片时会停在 `collect`，因为没有提交结构和动作证据。把左前坐垫缝线从 82 针减到 1 针会指向座垫和内衬，后侧窗表面异常会指向后侧窗。

```bash
python3 -m pip install "langgraph==1.3.2" "typing_extensions==4.16.0"
python3 -IB modeling/touring_workshop.py
```

这条命令需要命令行能找到 Blender。默认只读检查随包工程，可用 `--model` 指定编辑副本，用 `--out` 指定新建的证据目录。初始机位要保留 D1、4810 × 2743、100% 输出比例。代码比对 10 组几何记录与 128 个座舱对象的求值结果。变化会返回 `examine`，一致时返回 `render_required`，渲染和观感仍须单独检验。几何摘要按 Blender 4.5.18 LTS 固定，跨版本差异需要人工复核。`--build` 只接受校准过的 Contour 源文件，公开副本不含该源文件。

## 建模参考

- 对照 [劳斯莱斯的 Series II 车型资料](https://newsroom.rolls-roycemotorcars.com/rolls-royce-phantom-a-new-expression/) 看中网、灯带和轮圈。此项目为独立视觉研究，无原厂认证。
- [Khronos CarConcept](https://github.com/KhronosGroup/glTF-Sample-Assets/blob/main/Models/CarConcept/README.md) 展示车漆底层、微表面与清漆的分工。[PBRT 的 BMW M6 场景](https://github.com/mmp/pbrt-v4-scenes/blob/master/bmw-m6/bmw-m6.pbrt#L79-L84) 将金属导体粗糙度和表面涂层分开。
- [LumiFlow 的高光定位代码](https://github.com/ProductViz/LumiFlow/blob/main/operators/positioning/highlight_ops.py#L126-L178) 展示从视线与法线推算反射方向的方法，可用来追踪灯罩或车漆里一条亮带对应的光源。
