# Blender 建模检查与截面回转建模

## Phantom VIII Series II · Heritage

[图册与逐区对照](../studies/phantom-heritage/README.md) · [组装与重开](heritage_workshop.py) · [实拍复核](followup.py) · [工序与机位](heritage/) · [图回归](test_heritage_graph.py)

### 在仓库根离线复算

```bash
python3 -IB studies/phantom-heritage/review.py --previous
python3 -IB studies/phantom-heritage/review.py --detail
python3 -IB studies/phantom-heritage/review.py --repeat
python3 -IB studies/phantom-heritage/review.py --lighting
```

所有命令都支持 `--json`。可用 `--all` 展开 34 处车身和场地、16 个胎壁区及 4 组轮圈金属。`--previous` 是历史诊断，资料完整时可以成功返回并列出已知的 13 个问题。其余模式按 Touring 基准判定。历史退步项或五个保护区没有严格改善、其他区域比 Touring 更差、组件保留检查失败，任一情况都会返回 1。缺测或输入错误返回 2，统计复算正常返回 0。仅比 Parade 偏差增大时会列出复看项，仍可返回 0。这些退出状态只适用于复算命令。

### 判断顺序

1. **锁定基准。** `compare` 复用实拍的相机、分辨率、曝光和取样框。`reconcile` 根据 Parade 与 Touring 的实拍误差选取历史退步项。每项必须优于 Touring，追平仍需返工。原来较好的位置也查新增退步。颜色、亮部占比和亮度分位数分别比较。
2. **查光路。** 每项记录首先要动的物理参数、主偏差的方向、一起复查的部位和复拍机位。先追踪天空、灯布、树线或邻车，再决定是否需要调玻璃、漆面或金属。一次试算只用于选择下一轮实渲。保留主图和第二次独立打开后的读数。
3. **保留轮组与内饰。** `wheel_review` 对前后胎和轮圈逐区比较，保护上一次收复的 4 个胎壁区和轮心盖。单独列出所有比 Parade 偏差增大的位置。`retention_check` 对照上一版组件的几何、材质槽和节点记录。仅凭单版结构合格无法证明跨版保持。
4. **处理异常。** 有缺测进入 `collect`，发现缺陷进入 `repair` 并定位到工序、零件及复拍机位。完整核对后进入 `review`，留给人看曲面、材质和动画。验证结果不会触发上传。

车辆运动检查覆盖 24 组通用检查和 44 个可选专项。新增的 6 项分别核对活动灯光与贴图、反光板全程遮挡、格栅内折与亮边分材质、进气口贯通、重开复拍和固定车体换光对照。缺少专项对应的机位或原物件证据，不能用其他机位代替。

[公开复算](../studies/phantom-heritage/review.py)只带数值与保留摘要，`pixels_checked` 为假。即使全部 54 区改善，也仍然返回 `collect`。完整案例另需实拍、原始 PNG、三版模型、渲染任务、逐帧证据和测量摘要。轻量与高清重建各自验证，不能互换照片读数。

## Phantom VIII Series II · Parade

[新图册与摄影棚工程](../studies/phantom-parade/README.md) · [运行入口](parade_workshop.py) · [八个工序](touring/parade/) · [轮区算法](wheel_review.py) · [回归](test_parade.py)

从仓库根执行。结构复核和从 Touring 另存需要命令行可以找到 Blender 4.5.18 LTS，Python 需安装 LangGraph 和 typing_extensions。只复算图册中的读数可用标准库。

```bash
python3 -IB modeling/parade_workshop.py
python3 -IB modeling/parade_workshop.py --build --out ../parade-build
python3 -IB studies/phantom-parade/review.py --previous
python3 -IB studies/phantom-parade/review.py --all
python3 -IB studies/phantom-parade/review.py --body
python3 -B -m unittest -v modeling.test_quality modeling.test_touring modeling.test_phantom_study modeling.test_wheel_review modeling.test_parade
```

- **复核现有车**　默认重开本版摄影棚工程，检查 10 组测站、轮胎属性、轮心、座舱、26 个相机和 92 份材质记录。传 `--model` 可核对另存的编辑副本，源件应停在第 1 帧、D1、四门手动值为零。为保留记录，加 `--out 新目录`。若改了后门扬声器，会转回声网孔口、外圈与前后门顺序的检查，另列复拍机位。切面后的编号差异需先核对坐标映射、有向面环和材质，再判断是否改变外形。
- **另存重建**　`--build` 默认读取已封存的 Touring 摄影棚版。核验原件及工序摘要，依次制作座椅、扶手、驾驶位、画廊、车门、轮组、镜头与灯光。重新打开新副本检查，保留输入。返回 `render_required` 时，实拍、材质近景和影片仍需另外验收。重建只比较可测对象，保存文件的字节序列可能不同。
- **诊断轮区**　`wheel_review` 单列前轮 12 区、后轮 4 区和 4 类金属。使用 Contour、Touring 与当前值，缺值要求补测，退步列出涉及的零件。已恢复的区域无法抵消尚未修复的一项。初始 34 处车身比较仍使用 Daylight 作基准，旧例仍可单独运行。
- **复核证据**　Parade 的完整运动案例使用 24 组规则和当时的 38 个专项。出现缺件返回 `collect`，发现缺陷返回 `repair`，满足所选检查的证据要求后才到 `review`。在车门和座舱出现同名部件时，先看所在总成。T11 的 `tread` 和 `sidewall` 是同一个镜头的两种画幅，不能作为两个独立机位同时计数。本例用前者验收，后者作补充展示。
- **像素和统计**　本例的完整资料包将 4 张轮组输入图、各版工程、渲染作业与旧的标定记录绑定。[采样表](wheel_sites.npz)只存两套画面位置的线性索引差分，起点为左上角。遇到适用的旧模型或标定版本，Blender 按这些位置重读 PNG 中的像素，核对分位数或中位数与报告逐项相符。其他车型应单独标定。用 `review.py` 调用图时只有脱敏统计量，`pixels_checked` 为假。

## Phantom VIII · Touring 实例

[车型工程、实渲与使用说明](../studies/phantom-touring/README.md) · [检查入口](touring_workshop.py) · [建模工序](touring/phantom/) · [独立测试](test_phantom_study.py)

普通车用下方的通用入口。复算本例时，从仓库根运行下列命令。

```bash
python3 -IB studies/phantom-touring/review.py --previous
python3 -IB studies/phantom-touring/review.py --all
```

`compare` 读取 34 处同框统计，`reconcile` 先从 Daylight 和 Contour 的比较中选出 6 处，再逐一检查 Touring。名称 `pantheon` 和 `trim_finish` 在此版本指同一项格栅表面复核，不可重复登记。通用规则与单件观察分开计数。只比较颜色无法通过整车检查。

运行 `python3 -IB modeling/touring_workshop.py` 需要 Blender、LangGraph 和 typing_extensions。它核对摄影棚副本中的 104 处表面记录、142 处接触记录、13 个通孔组件和 128 个座舱对象。由实际对象名称选择复核机位，避免把后窗曲面问题发给方向盘。界面标记 `render_required` 时仍需继续做实渲。

[摄影脚本](touring/phantom/stills.py)包含 D7 左侧开门座舱和 T8–T16 九个近景。`sidewall` 与 `tread` 共用 T11，前者为 4∶3 全标构图，后者保留 3∶2 局部构图。

## 先确定检查范围

从仓库根运行。Python 3.10 及以上的标准库可以生成计划、核对不含媒体的记录，并运行合成测试。安装 LangGraph 和 typing_extensions 后，入口使用同一套规则构建可接入工作流的图。直接调用 `graph.invoke(request)` 时只处理传入的观测，文件绑定和媒体解码需要走 `load_case` 或命令行。

```bash
python3 -IB modeling/quality_graph.py --asset vessel --json
python3 -IB modeling/quality_graph.py --asset car --motion
python3 -B -m unittest -v modeling.test_quality modeling.test_touring
```

[检查规则](lessons.json)覆盖车辆、器物、硬币、机器人、人物、普通物件和动物。`--motion` 加入运动检查。`--focus wear chemistry mechanics effects` 选择专项提醒。每条规则列出要观察的现象和返工办法。只给资产类别时不会读取场景或图片。

[决策脚本](quality_graph.py)按参照、几何、装配、材质、光照、运动和出图的顺序处理适用工序。

| 返回值 | 下一步 |
| --- | --- |
| `plan` | 按清单确定对象、机位、测站和对照基准。 |
| `repair` | 从首个有缺陷的工序开始返工。`failed` 保留后续问题，`actions` 分开列出缺陷和漏测对象。 |
| `collect` | 按 `missing` 补测。未找到对象、计数为零或未覆盖的局部都需要补证。 |
| `review` | 已交记录未显示缺陷，仍需对照参考图和原尺寸局部作目视复核。 |

使用 `--check` 时，待目视复核返回 0，计划、缺证或返工返回 1，参数错误、文件缺失或记录冲突返回 2。检查结果仅适用于指定的数字模型、机位和样本，不能据此推断加工公差、真实材料性能、承载能力或运动安全。

## 从现有场景复核

[场景读取器](inspect_blend.py)和[媒体读取器](media_probe.py)需要命令行可找到 Blender 及其随附的 NumPy。仅使用自己信任且有权读取的本地输入。场景检查在后台禁用自动脚本，不另存模型。检查输出目录必须是新目录。

可以用下文回转示例已经生成的 `profile.blend`。其中 `Profile` 是可编辑截面，控制网格没有四边面时会检查修改器生成的表面。

```bash
work="$(mktemp -d)"
printf '%s\n' '{"asset":"vessel","motion":false,"surfaces":["Profile"]}' > "$work/profile.json"
python3 -IB modeling/quality_graph.py --inspect ../celadon-study/profile.blend \
  --profile "$work/profile.json" --out "$work/scan" --json
python3 -IB modeling/quality_graph.py --case "$work/scan/case.json" --check
```

先看 `inspection.json` 中的测量明细。以上配置只查表面和离线重开条件，仍缺轮廓、材质、机位等记录，复核会返回非零。若已有缺陷，先修缺陷，再补测。

- `case.json` 的 `files` 按角色登记文件，每项含相对案例目录的 `path` 与 `sha256`。`reports` 列出同格式的报告条目。更换模型、检查配置或图像后须重新核对摘要。
- 每份报告的 `inputs` 绑定模型及用到的原件。`checks` 按规则记录实际检查数 `tested`、缺陷数 `bad` 和说明 `note`。提供 `objects` 时，分件计数必须与汇总相符。指定 `details` 的局部检查还要提交对应的分件与机位。
- 可用 `--rag` 显式指定只读 SQLite 文件。表 `cards(id, record)` 的 `record` 为含 `title` 和 `method` 的 JSON 字符串，键可用规则名、`规则名.资产名` 或 `detail.近景名`。例如 `surface.car` 在车辆检查中提供提示，在其他资产中只作背景。知识卡不参与计数。

## 如何判断需要返工

**曲面与反射**　四边面检查两种对角线剖分，分别报告法线翻折和塌缩短边。车辆的 `specular_patches` 可按固定相机和命中掩码对照反射向量，也可沿规则控制网格比较坡角回摆。首次省略 `prior` 可取测量值，只有已确认的缺陷样件才适合作为返工对照。机位、测站或命中范围变更时重新采集基准。

**脊线**　仅在设计明确要求单调的区段检查。对 `ridge` 指定行列数、左闭右开的行列范围、前进方向和高度轴。逐根累加相邻高度的正向回落量。缺面、零面积或测站顺序错误时保留待查。不要跨设计折线套用这一判断。

**装配与通孔**　用求值后的三角面核对指定零件对。网格孔数正确也可能堵塞，射线没有命中也可能从外侧绕过。下面是一个合成方孔示例，沿 X 轴检查，坐标对依次为世界 Y、Z 毫米值。

```json
{
  "asset": "car", "motion": false,
  "perforated_inserts": {"web": []},
  "bore_probes": {
    "web": {"axis": "X", "rays_mm": [[0,0, 0,1, 0,-1, 1,0, -1,0, 6,0]]}
  }
}
```

在 `checks.vent_fit.objects` 中，每孔前五条射线应当穿过同一个有边环包围的孔，最后一条应当击中肋条，对应 `bore_hits` 为 `000001`。还要核对 `bore_groups`，不同孔不能共用通道。这里只检查声明的格网与离散测点，不推断后方净空或流量。

**材质与光照**　从实际赋给面的材质槽追到活动输出，分开核对底漆与清漆的法线，复杂混合需另查。固定曝光后逐项改变光源与曲面。在同一局部窗口分别比较亮度中位数和高百分位，防止暗部改善掩盖亮边丢失。RGB 中位数、亮度百分位和高亮面积占比按各自单位比较。

**多机位复核**　`reference` 可用 PNG 或 JPEG。实渲 `main`、`alternate` 用 PNG，并各附 `_job` 记录。媒体检查核对来源摘要、画幅和不同机位，拒绝重复像素。配置 `prior_model`、`prior`、`prior_job` 和 `swatches` 可查看 `comparison.attention`。开启 `track_regressions` 时再绑定上版模型、画面、作业和案例，沿用原窗口，分别列出尚未恢复和新增的退步。合成案例见 [test_touring.py](test_touring.py)。

[机位辅助函数](touring/cameras.py)在 Blender 中按调用方提供的 `views` 添加相机，不保存文件。每个机位需给出 `name`、`position`、`aim`、`sensor_mm`、`lens_mm`、`near_m`、`far_m`、`focus_m` 与 `f_stop`，场景单位为米。用 [optics](touring/measure.py) 回读投影、变换及手动焦点，避免相机改位后沿用旧记录。可选的 Blender 解码测试需显式设置 `BLENDER_MEDIA_TESTS=1`，使用合成图样。LangGraph 检查点与双入口对照测试只在安装相应依赖时运行。

## 截面回转建模

从一条毫米截面生成可编辑的 Blender 器物、网页三维模型和渲染图。示例 [青瓷双弦纹小瓶](celadon.json) 是原创练习，设计高度 164 mm，最大直径 116 mm。器身、足、内腔、颈部两道弦纹和口沿都来自截面，釉面开片、色差和露胎位置为程序化外观。

## 生成与编辑

在 Blender_Agent 仓库根目录运行。需要 Python 3.10+、命令行可找到的 Blender，实测版本 4.5.18 LTS。使用 Blender 附带的 NumPy、Cycles 和 glTF 扩展，无需 Bob、模型权重或网络。最后一个位置参数必须是新目录。

```bash
python3 -B modeling/build.py modeling/celadon.json ../celadon-study --resolution 1440 --samples 64 --bake-size 2048
```

省略 `--bake-size` 时 GLB 仅保留素色釉面。传入 256、512、1024、2048 或 4096 时，导出前按旋转角和截面弧长铺设 UV，把程序材质的基础色烘焙到内嵌的方形 PNG 贴图。表面凹凸、分区粗糙度和展台布光保留在 Blender 中。渲染图默认边长 1080 px，32 个采样。

| 结果文件 | 用途 |
| --- | --- |
| `profile.blend` | 在大纲选中 Profile，切到正视图，Tab 进入编辑模式。G 后按 X 改半径，或按 Z 改高度。保留 Z 轴 Screw 修改器，编辑后另存副本。 |
| `profile.glb` | 已计算修改器的实体网格，可在网页旋转。仅含器物。 |
| `profile.png` | 原生材质、釉面、灯光和接触阴影的 Cycles 渲染。 |
| `design.json` | 规范化后的毫米截面、分段数、设计尺寸及理论体积。 |
| `reopen.json` | Blender 重开和 GLB 重新导入后的实测结果。只对应生成时的副本。 |

修改 [示例](celadon.json) 后重新构建时，也可删除 `size_mm` 让程序重新计算尺寸。纯数值入口为 `from modeling.build import design`，对已解析的 JSON 对象调用 `design(data)`。从照片建模时可把已提取的截面通过同一入口交给 Blender。

## 截面写法

下面是外径 40 mm、高 40 mm、壁厚 2 mm、底厚 3 mm 的直壁杯。每对数字依次为半径和高度。从底面轴心沿实体外壁走到口沿，再沿内壁回到内部底面轴心。材料在这条轮廓内部。不要在末尾重复起点。

```json
{
  "profile_mm": [[0,0],[20,0],[20,40],[18,40],[18,3],[0,3]],
  "segments": 192,
  "glaze": "#78a99e"
}
```

- `profile_mm` 必填。封底截面只有两个相邻的轴上点，首尾视为相邻。全部离轴时生成通心体。正向与反向均可，程序自动调整点序。只接受单一无自交的截面。
- 输入采用毫米，单个坐标绝对值不超过 1000，非零半径至少 0.1。JSON 不超过 64 KiB，截面限 3 至 512 点。相邻点间距至少 0.01 mm，需合并相邻共线边。
- 可选 `segments` 默认 192，范围 32 至 512，须为 4 的倍数。可选 `glaze` 使用 sRGB 十六进制色值。可选 `size_mm` 按最大直径、最大直径、高度核对。若提供 `stock`，应为 `revolve`。
- 仅消费几何与材质参数。输入里已有的体积、亏格或程序片段不参与构建。极薄壁或点距不足导致浮点精度损失时，导出可能无法通过复核。孔阵列、非轴对称构件和手柄需另外建模。

## 复核依据

在每个线段上积分半径平方，乘 π 得到材料体积，内壁逆向抵扣空腔。将 π 换成 `n × sin(2π/n) / 2` 得到分段网格的理论体积。程序检查方向一致、闭合、连通分量为一及欧拉示性数。对副本修改半径 1% 并核对直径相应变化，修改不写回。渲染后另起 Blender 校验原生工程，导入 GLB 再测四个子午面，最后核对源文件摘要。只有复核完成才创建新输出目录，以 `reopen.json` 作为最后一项。

计算检查沿用 JARVIS 的数值量级，包围盒坐标允许相差 0.001 mm，截面点空间距离上限 0.005 mm，网格体积相对偏差限 0.00005。这些阈值用于数字模型往返检查。它们不代表实物测绘、制作公差、胎土物性或材料老化的精度。

## 方法与验证

本工具沿用 JARVIS 的回转截面建模思路，在这里独立完成轮廓检查、解析体积计算、参数网格生成和几何回读。所需代码都在本仓库内。[建模入口](build.py)负责规范化和输出保护，[Blender 驱动](revolve.py)生成器身、内腔、釉面与贴图，并在另一次 Blender 进程内复核工程。所有尺寸以毫米输入，Blender 场景使用米。

运行 `python3 -B -m unittest -v modeling.test_profile` 复核数值、实际 Blender 构建、导出、贴图和旧文件保护。使用已安装 NumPy 和 Pillow 的 Python 加上 `modeling.test_photo` 可复核照片轮廓拟合。

## 轮胎和轮圈怎样分开复核

同一视角下，胎壁暗部和亮边可能同时变化。对橡胶区分别计算亮度的第 10、50、90 百分位与参考值之差，再取三个绝对值的平均。对金属区先按十二个扇区计算中位亮度，再取各扇区绝对误差的中位数。不要把两种误差合成一个分数。

[合成用例](test_wheel_review.py)用四组输入演示怎样逐区比较。参考值放在 `reference`，较早版本、上次版本和当前版本分别对应 `prior`、`anchor`、`main`。如果上次误差大于较早版本，当前只有严格低于较早版本才算改善。另列追平、新增退步和缺失的读数。

[取样函数](media_probe.py)按输入数组顺序接收行列下标，调用方应提供对应的图像尺寸和同一机位下的配准结果。核对尺寸无法排除裁切和视角变化。[轮区对照](wheel_review.py)可通过 `graph.invoke` 在内存中接收 `wheel_samples`。合成样例和数值对照不会证明图像来源、装配质量或几何尺寸。运行 `python3 -m unittest discover -s modeling -p 'test_wheel_review.py' -v` 可在安装 NumPy 的环境中复算，无需启动 Blender。
