# 从一张馆藏照片拟合截面

侧面接近正视、器物居中、口足可见且大致旋转对称时效果最好。[铜红釉瓶](https://www.metmuseum.org/art/collection/search/51003)和[高足杯](https://www.metmuseum.org/art/collection/search/52940)使用大都会艺术博物馆公有领域照片。原图在 `gallery/assets/red` 和 `gallery/assets/cup` 各自的 `reference.jpg`。

从工程根运行以下任一命令，输出位置必须是新目录。Linux 实测使用 Blender 4.5.18、Python 3、NumPy 和 Pillow。可用 `PHOTO_PYTHON` 指定带依赖的解释器。需能从当前进程的 PATH 调用 Blender。

```bash
./photo_examples/rebuild.sh red work/red
./photo_examples/rebuild.sh cup work/cup
```

`section.json` 记录拟合结果和图像摘要，`model/` 保存基础几何，`finished/` 包含釉色、近景、工程、GLB 和 Blender 重开记录。脚本只处理上面两张原图的专用材质。

## 换一件器物

复制 [red.json](red.json) 或 [cup.json](cup.json)。每行 guides 依次填图像行号、中心列和估计半径，单位均为像素，以应用 EXIF 方向后的左上角为原点。从口沿到足底，在轮廓突变处加密。height、diameter、wall 和 floor 使用毫米。默认按最大径缩放，只有馆方提供口径且按口沿拟合时才写 `"rim": true`。

```bash
python3 -B photo_profile.py image.jpg guides.json work/study --trace-only
python3 -B modeling/build.py work/study/section.json work/object --resolution 1080 --samples 32
```

算法在标注附近寻找左右边缘，并用背景差异降低釉面高光的干扰。检查截面再生成模型，必要时回调控制点。内腔、壁厚、足底和背面细节依靠假设，不能由单张照片唯一确定。夸张透视、把手、镂空和非对称纹饰需要额外建模。尺寸校验只说明数字文件符合输入，并不能证明文物精确复原。参见[几何校验方法](../modeling/README.md)和[图录](../gallery/index.html)。
