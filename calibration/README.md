# 三件馆藏器物的器形校正

以馆方公布的尺寸和图像为参照，从空场景生成有内壁的网格，用程序材质表现釉色、积釉和铜锈。三件的基础尺寸在 [objects.json](objects.json)，手绘截面、纹饰、相机与材质参数在 [finish.py](finish.py)。这里的尺寸来自大都会艺术博物馆的藏品记录，数值校验只用于核对数字模型。

| 代号 | 馆藏记录 | 基准尺寸（毫米） | 估计部分 |
| --- | --- | --- | --- |
| vase | [天蓝釉梅瓶](https://www.metmuseum.org/art/collection/search/52916) | 高 211，径 106 | 足径、双侧贴饰的厚度和内壁 |
| bowl | [建窑兔毫盏](https://www.metmuseum.org/art/collection/search/48112) | 高 75，径 124，足径 41 | 兔毫走向、近足止釉线和底厚 |
| gu | [青铜觚](https://www.metmuseum.org/art/collection/search/42173) | 高 210，径 127，足径 71 | 扉棱、纹带起伏、锈层分布和壁厚 |

## 从空场景复建

从仓库根执行。以下两条命令分别建模和验收。需在 PATH 中提供 Blender，已用 4.5.18 LTS 测试。将 `vase` 换成 `bowl` 或 `gu` 即可选择器物，每次指定新的目录。最后两项为方图边长和 Cycles 采样数。首次试跑可以用 `256 2`。

```bash
blender -b --factory-startup --disable-autoexec --offline-mode --python-exit-code 1 -P calibration/finish.py -- vase ../vase-demo 1440 48
blender -b --factory-startup --disable-autoexec --offline-mode ../vase-demo/model.blend --python-exit-code 1 -P calibration/check.py
```

`model.blend` 包含可编辑的器身、灯光与相机。`model.glb` 只保留器物和嵌入的颜色贴图。`hero.png` 与 `detail.png` 是整体和近景。`section.json` 记录控制截面与来源。第二条命令再次打开工程，测量网格、检查外链和主体拓扑，再导入 GLB 比较尺寸与体积。检查通过才创建 `report.json`，已有报告受写入保护。低层命令中断时可能有中间文件，请把报告和命令退出状态一起核对。

测试可运行 `python3 -B -m unittest -v calibration.test_rebuild calibration.test_png`。主件闭合检查只覆盖器身，贴饰独立成件，未验证铸造工艺或使用过程。
