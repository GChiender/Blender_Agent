# 幻影 VIII Series II · Heritage

[![幻影标准轴距版，草坪日光下的前侧视角](images/daylight.jpg)](images/daylight.jpg)

[前版同机位](../phantom-parade/images/daylight.jpg) · [新版同机位](images/daylight.jpg) · [整车侧前](images/profile.jpg) · [四门全开](images/coach.jpg) · [车尾接合](images/rear.jpg) · [8 秒四门巡游](Phantom_VIII_daylight.mp4)

这是按 [2022 年 Series II 资料](https://newsroom.rolls-roycemotorcars.com/rolls-royce-phantom-a-new-expression)和一张实拍制作的标准轴距视觉研究。车辆轴距取 3552 mm。本机主图用 Blender 4.5.18 LTS 和 Cycles 渲染，分辨率为 4810 × 2743。图册保留完整画幅。测量用本机 16 位 PNG，网页 JPEG 只作展示。

**两次独立渲染都收复了 13 处退步。** 用下方的高清重建命令也可复现 13 处改善。本机原件和公开高清重建的 34 个车身与场地测区均比 Touring 和 Parade 更接近原照。轮组保留了前版的几何与材质，20 个轮区仍优于 Touring，详见[轮胎与轮圈](#轮胎与轮圈)。轻量版适合离线预览，本次复现了 13 处中的 8 处。

## 重建场景

下载[完整仓库](https://github.com/GChiender/Blender_Agent/archive/refs/heads/main.zip)后解压，在仓库根运行。需要 Python 3.10 或更新版本，Blender 使用 4.5.18 LTS 实测。以下任选一条，输出目录须尚不存在。Blender 不在 PATH 时，加上 `--blender` 和可执行文件的完整路径。Windows 可将 `python3` 换成 `py -3`。

```bash
# 高清，明确允许从 Poly Haven 下载 3 个文件，共 229331274 字节
python3 -IB modeling/heritage_workshop.py --build --download --out ../heritage-hd

# 高清，复用本地目录里的同名原件，全程离线
python3 -IB modeling/heritage_workshop.py --build --textures ../textures --out ../heritage-local

# 轻量预览，直接使用仓库素材，全程离线
python3 -IB modeling/heritage_workshop.py --build --out ../heritage-park
```

将 `--build` 换成 `--plan` 可核对本地文件和所选模式。预检不会下载素材、运行 Blender 或写出工程。高清下载路径固定，贴图逐一核对字节数和 SHA-256，重新打开后再查在用节点、像素尺寸及色彩空间。输入不符时会中止。下载模式的原始贴图只留在临时目录，完成后已内嵌到输出工程。

- **主车**来自 [Parade 摄影棚版](../phantom-parade/Phantom_Parade.blend)。[Park.blend](Park.blend) 提供草坪、植被、围栏、光源和世界环境。[Pearl.blend](Pearl.blend) 只含静止的背景车，补足车门、轮拱与轮圈中的真实场景反射。请用[组装脚本](../../modeling/heritage_workshop.py)把三者装入同一场景。
- **输出目录**中的 `Phantom_VIII.blend` 可以直接编辑，`assembly.json` 记录源件、工序与输出摘要，`lighting.json` 记录重开后的灯光、材质和邻车。默认停在 D1 第 1 帧，F12 可查看主图。第 96 帧四门开启，第 192 帧回到闭合。动画摄影机为 D6，24 fps。
- **对照范围**包括主车、场地、机位和开门运动。公开版从单场景的摄影棚副本组装，不含本机的工艺剖面等辅助场景。未提交私人照片、原工程或本机运行日志。

### 可选的复拍命令

下面以高清下载版为例。近景命令仅在内存中布置机位和灯光，保留输入工程。可以用 `--quick` 快速看构图，也可加 `--cpu`。关门补图请使用新目录。

```bash
blender -b --factory-startup --offline-mode -Y ../heritage-hd/Phantom_VIII.blend --python-exit-code 1 -P modeling/heritage/details.py -- ../details brightwork intake_detail wing_reflection
blender -b --factory-startup --offline-mode -Y ../heritage-hd/Phantom_VIII.blend --python-exit-code 1 -P modeling/touring/parade/stills.py -- ../interior wheel hub_detail cockpit saloon_match
blender -b --factory-startup --offline-mode -Y ../heritage-hd/Phantom_VIII.blend --python-exit-code 1 -P modeling/heritage/closed_fascia.py -- ../closed
```

## 13 处实拍对照

| 格栅内折与亮边 | 网孔与进气口 | 翼子板与玻璃 |
| --- | --- | --- |
| [![格栅](images/brightwork.jpg)](images/brightwork.jpg) | [![双层进气口](images/intake.jpg)](images/intake.jpg) | [![翼板映出的树线](images/wing.jpg)](images/wing.jpg) |

先用已交付的 Parade 和 Touring 对同一张照片复算，锁定 Parade 误差更大的 13 个位置。保留原机位、全部取样框、曝光、像素滤波宽度 1.42 与固定随机种子。下面的数字是实拍与渲染的偏差，同一行越低越好。前 12 行比较三个颜色通道中位数的欧氏距离，最后一行比较亮度第 95 百分位的绝对差，各行不合并打分。

| 位置 | Touring | Parade | Heritage | 重开复渲 | 优先检查的光路或表面 |
| --- | ---: | ---: | ---: | ---: | --- |
| 草坪 | 2.6446 | 2.6617 | 0.5672 | 0.5672 | 草尖和草皮的反照率 |
| 风挡中段 | 1.4978 | 1.5469 | 0.2594 | 0.2594 | 天空中部的云层过渡 |
| 风挡左上 | 4.4565 | 4.5149 | 0.3315 | 0.3315 | 树冠上方的高亮云边 |
| 前侧窗 | 1.6589 | 1.6664 | 0.6865 | 0.6865 | 前门玻璃映出的树线 |
| 上折线 | 1.7119 | 1.7398 | 0.2857 | 0.2857 | 灯上棱线映出的高空暖光 |
| 车顶 | 7.0653 | 7.0752 | 0.4078 | 0.4078 | Above the hedge / Sky 反光板 |
| 格栅整体 | 4.7480 | 4.7544 | 3.9201 | 3.9201 | 直瀑叶片的缎面回折和抛光唇口 |
| 围栏 | 2.1647 | 2.2480 | 0.2160 | 0.2160 | 林绿色织物的明暗纱线 |
| 轮拱 | 0.8796 | 0.9420 | 0.4169 | 0.4169 | Sky silk 下段的草地反光 |
| 前侧全景 | 27.6922 | 27.7205 | 23.6119 | 23.6119 | 车身侧面的宽幅环境反射 |
| 前灯截带 1 | 4.4809 | 4.5164 | 0.4305 | 0.4305 | House / Blue window 上部檐口 |
| 前灯截带 2 | 5.5994 | 5.6092 | 0.8543 | 0.8900 | House / Blue window 中部窗带 |
| 中部网孔 P95 | 0.2543 | 0.3155 | 0.0331 | 0.0337 | 下进气口中段冲压折边 |

- **玻璃和上车身**沿反射方向分别调整天空、树冠、窗形反光板和灯布的亮暗过渡。风挡和侧窗仍使用原来的玻璃。车顶、前侧窗和[灯组](images/lamp.jpg)需要从不同角度复拍。
- **格栅**分离 22 片叶片的内折材质，分别控制纵向磨纹、缎面与抛光唇口。在格栅局部附加观察窗内，暗部 P5 从 23.8 降至 16.7，亮部 P90 从 151.7 升至 162.4。实拍分别约 7.0 和 192.3，暗缝层次和亮边反差还有差距。旧版格栅整体在重复渲染时曾跨过 Touring 的微小差值，因此保留最初列出的全部 13 项并复拍。
- **进气口**分开调整腔底与翻边。上、中和侧下三处各验 P50 与 P95，另数五块网板的 235 个贯穿孔，检查 33 个邻件组合。
- **前侧全景**在原有布光外加入低位反光布，核对位置、面积和角度。六块实体板沿 192 帧运动和六个固定机位检查，未检出入镜。全景仍是本表偏差最大的一行，能看到透视、树枝和场地布局的差异。

用于评估的外观照片也参与了调参。各项是同一场景的复拍结果，无法推算其他车辆或场地的准确度。34 个几何标志点的投影误差中位数约 55.7 像素，最大约 157.5 像素。几何点与表内的取色窗各自统计，不能把颜色偏差换算成实物尺寸误差。

## 轮胎与轮圈

| 前轮胎肩 | 胎壁压字 | 轮心盖 | 后轮胎壁 |
| --- | --- | --- | --- |
| [![前轮](images/wheel.jpg)](images/wheel.jpg) | [![压字](images/tyre.jpg)](images/tyre.jpg) | [![轮心盖](images/hub-detail.jpg)](images/hub-detail.jpg) | [![后轮](images/rear-wheel.jpg)](images/rear-wheel.jpg) |

四条胎体共 558,096 个顶点。轮胎和轮圈沿用原件，独立检查接地与轮心支承。16 个胎壁区使用亮度 P10、P50、P90 的平均绝对差，4 组轮圈金属各取十二扇区亮度中位数与实拍的绝对差，再取中位。下表列出上一版收复的五项。

| 重点区 | Touring | Parade | Heritage | 重开复渲 |
| --- | ---: | ---: | ---: | ---: |
| 前轮上段 | 11.0904 | 8.7822 | 8.9906 | 8.9894 |
| 前轮胎肩 | 7.3445 | 2.7048 | 2.8939 | 2.8868 |
| 前侧胎壁 | 12.0679 | 0.6208 | 0.5965 | 0.5974 |
| 后轮下段 | 13.9217 | 4.6781 | 4.7388 | 4.7352 |
| 轮心盖 | 4.3856 | 2.2038 | 2.2057 | 2.2057 |

相对 Parade，首张 11 处、复渲 12 处的误差增大，另外一处在前胎下侧。首张增加最多的是轮圈嵌件，约 0.431 个显示码值。将同一辆新版车临时放回上版的室外照明和场地，再用相同机位渲染，20 区误差相对 Parade 的绝对变化最大约 0.0143。这能帮助区分反射环境与零件变化。旧光照的结果不参与新版判定。

## 座舱与运动

[![关门拍摄的方向盘、仪表与木饰](images/fascia-shade.jpg)](images/fascia-shade.jpg)

[![座舱与前后对开门](images/salon.jpg)](images/salon.jpg)

| 驾驶位 | 后排 | 细节 |
| --- | --- | --- |
| [![方向盘及仪表](images/cockpit.jpg)](images/cockpit.jpg) | [![后排星空顶](images/lounge.jpg)](images/lounge.jpg) | [![时钟与画廊](images/clock.jpg)](images/clock.jpg) |
| [三联仪表](images/dials.jpg) · [仪表与木饰](images/dash.jpg) · [出风口与中控](images/climate.jpg) | [后排参考角度](images/saloon-match.jpg) · [扶手](images/armrest.jpg) · [座椅和锁舌](images/belt.jpg) | [立体画廊](images/gallery.jpg) · [折面](images/folds.jpg) · [座椅针脚](images/leather.jpg) |
| [开门仪表台](images/fascia.jpg) | [前门内饰](images/front-door.jpg) | [双声网](images/speaker.jpg) |

对照 [Rolls-Royce 后排照片 P90462865](https://newsroom.rolls-roycemotorcars.com/asset/9cd363c0-e40d-4370-b297-ffe4acf3835a/P90462865_highRes_rolls-royce-phantom-)和[前版资料](../phantom-parade/README.md)保留酒红色双道软包、扶手、时钟和星空顶。参照照片来自不同配置。车辆采用左舵和公里制，屏幕与指针内容固定。保留检查对照 336 个轮组、1243 个座舱及门框和 234 个门内饰对象。几何、材质槽与节点记录相同。分别核对座椅的 146 条接触曲线和门饰随动。

[日光主图](images/daylight.jpg)与座舱近景使用不同的照明设置。[关门补图](images/fascia-shade.jpg)固定 P9 机位，关上四门，撤下两块亮布，重新瞄准座舱灯，曝光由 1.35 调到 1.16，改用 AgX。在 3584 × 1820 画面的方向盘区域（左上角 274、330，右下角 1265、1370，右下边界不计），三个通道都达到 16 位上限的像素由 153,178 个降至 106 个，占比从 14.86% 降至 0.01%。补拍阴影更深，原来的开门全景保留。补图不计入 28 张原条件检查，也不参与实拍评分。

[四门巡游 MP4](Phantom_VIII_daylight.mp4)由 D6 连续渲染，1920 × 1080，24 fps，8 秒。先开前门，再开后门，依次关回。前门最大开度 65°，后门 68°。检查 38,400 组窗饰动态配对、四门开合与手动控制。车尾 27 个指定截面的 9,747 条射线均命中目标表面。范围限于数字几何与运动学，未做材料受力、真实焊接或原厂公差认证。

## 公开版重建实拍机位

| 高清外景 · 两张 8K 环境图 | 轻量外景 · 两张 1K 环境图 |
| --- | --- |
| [![高清外景实渲](images/park-full.jpg)](images/park-full.jpg) | [![轻量外景实渲](images/park-spot.jpg)](images/park-spot.jpg) |

[轻量版全车侧前](images/park-angle.jpg) · [翼板倒影](images/park-wing.jpg) · [轮圈](images/park-wheel.jpg) · [驾驶位](images/park-controls.jpg)

为了核对公开工程，重新从仓库输入组装，关闭并重开 Blender，用与主图相同的 D1 作业再渲染。早期公开版虽然与主工程的 33 组灯光和材质读数相同，却少了一辆会映进车身的珍珠白色邻车，轮拱及前侧全景出现偏差。补回 883 个网格、355 条曲线和 77 种材质，保留它自己的停放位置。另做仅改变像素滤波宽度的对照。

| 组装条件 | 像素滤波宽度 | 轮拱偏差 | 前侧全景偏差 | 收复历史退步 | 车身与场地优于两版 | 轮区优于 Touring |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| 高清初版，未放邻车 | 1.50 | 2.9937 | 32.9259 | 11/13 | 26/34 | 19/20 |
| 只调整滤波宽度，未补邻车 | 1.42 | 3.0642 | 32.9326 | 11/13 | 29/34 | 19/20 |
| 补回邻车的高清版 | 1.42 | 0.4192 | 23.6119 | 13/13 | 34/34 | 20/20 |
| 补回邻车的轻量版 | 1.42 | 0.8613 | 22.4329 | 8/13 | 17/34 | 18/20 |

以同一张参考图和原先的取样定义复核，高清重建收复 13 项。轻量重建收复 8 项。轻量版仍有草坪、上折线、围栏、前灯截带 1、中部网孔 P95 未低于 Touring。仅调像素滤波宽度时，上部网孔 P95 偏差从 0.3414 降到 0.0214，轮拱和前侧全景仍需补回邻车。未装邻车的两次测试只用于排查。

<details>
<summary>展开 13 个测区的本机、高清和轻量读数</summary>

| 位置 | 本机 | 高清重建 | 轻量预览 | 轻量相对 Touring |
| --- | ---: | ---: | ---: | --- |
| 草坪 | 0.5672 | 0.5672 | 3.4180 | 偏差较大 |
| 风挡中段 | 0.2594 | 0.2594 | 0.5509 | 改善 |
| 风挡左上 | 0.3315 | 0.3315 | 0.5749 | 改善 |
| 前侧窗 | 0.6865 | 0.6865 | 1.2584 | 改善 |
| 上折线 | 0.2857 | 0.2857 | 8.5687 | 偏差较大 |
| 车顶 | 0.4078 | 0.6899 | 1.2249 | 改善 |
| 格栅整体 | 3.9201 | 3.9201 | 4.2789 | 改善 |
| 围栏 | 0.2160 | 0.2160 | 2.9750 | 偏差较大 |
| 轮拱 | 0.4169 | 0.4192 | 0.8613 | 改善 |
| 前侧全景 | 23.6119 | 23.6119 | 22.4329 | 改善 |
| 前灯截带 1 | 0.4305 | 0.4305 | 4.6051 | 偏差较大 |
| 前灯截带 2 | 0.8543 | 0.8900 | 0.9811 | 改善 |
| 中部网孔 P95 | 0.0331 | 0.0336 | 0.9977 | 偏差较大 |

</details>

高清副本在 D1 机位的 3,424 个共用几何对象、4 种车漆的有效节点与 4 张外景贴图的解码像素均已核对。两版的完整渲染仍可有取样差异，另用高清副本的实际输出复验了 13 项。

使用轻量版时，车身着色器与高清版一致，环境纹理的角分辨率不同，细小树枝和抛光表面的反射可能改变。要按本页机位做视觉比较，优先选择高清方式。

## 复算与资料

```bash
python3 -IB studies/phantom-heritage/review.py --previous
python3 -IB studies/phantom-heritage/review.py --all --detail
python3 -IB studies/phantom-heritage/review.py --repeat
python3 -IB studies/phantom-heritage/review.py --lighting
```

[决策图说明](../../modeling/README.md) · [主图统计](measurements.json) · [复渲与换光统计](controls.json) · [文件摘要](SHA256SUMS)

`--detail` 提供逐区建议。初始判定只使用第一张原尺寸主图。`--repeat` 以第二次重开的完整读数单独判定。`--lighting` 增列前后两次重拍及相同场地控制组。命令读取已登记的统计值，不能从网页 JPEG 还原像素验收。验收所用实拍和测量用 PNG 保留在本机，公开复算没有读取原图，返回 `pixels_checked=false`。选择了几何或运动检查时，还要提供相应原件和报告。

使用 [Cycles 灯光组](https://docs.blender.org/manual/zh-hans/4.5/render/layers/passes.html#light-groups) 分解光源贡献，再回到三维场景调灯和材质，重新渲染完整画面。格栅回折面按 [Metallic BSDF](https://docs.blender.org/manual/zh-hans/4.5/render/shader_nodes/shader/metallic.html) 控制各向异性。场景使用以下 [Poly Haven CC0](https://polyhaven.com/license) 资产。

| 来源 | 内置轻量环境 | 高清环境所需的额外文件 |
| --- | --- | --- |
| [Cloudy Vondelpark · Greg Zaal](https://polyhaven.com/a/cloudy_vondelpark) | 1K HDR | `cloudy_vondelpark_8k.hdr` |
| [Greenwich Park 03 · Andreas Mischok](https://polyhaven.com/a/greenwich_park_03) | 1K HDR | `greenwich_park_03_8k.hdr` |
| [Grass Ground · Charlotte Baglioni](https://polyhaven.com/a/grass_ground) | 1K 颜色、4K OpenGL 法线 | `grass_ground_diff_4k.jpg` |

照片和品牌标识的权利归各自权利人。本项目为独立视觉复原研究。
