# 离线器物图录

完整下载并解压，再用浏览器打开 [index.html](index.html)。单击底部缩略图或右上角箭头换展品。对照图可以同时放大原图和渲染。三维模式需要 WebGL 2，可用鼠标、触屏或方向键转动，按 Home 复位。无法运行 WebGL 时仍可看图片和下载文件。

也可从仓库根目录运行以下命令，再访问 [本机图录](http://127.0.0.1:8000/gallery/)。用 Ctrl+C 结束服务。

```bash
python3 -m http.server --bind 127.0.0.1 8000
```

## 作品和依据

馆藏图像来自纽约大都会艺术博物馆（The Metropolitan Museum of Art），各件页面标注 Public Domain。图像与馆方记录通过以下链接对应。数字模型和渲染为独立习作。原创青釉双弦纹瓶没有馆藏原型。公开展示副本从生成脚本重建，未附工作原稿。

| 原图 | 大都会艺术博物馆藏品页 | 复核记录 |
| --- | --- | --- |
| [铜红釉瓶](assets/red/reference.jpg) | [51003](https://www.metmuseum.org/art/collection/search/51003) | [截面](assets/red/section.json) · [重开](assets/red/reopen.json) |
| [黑釉高足杯](assets/cup/reference.jpg) | [52940](https://www.metmuseum.org/art/collection/search/52940) | [截面](assets/cup/section.json) · [重开](assets/cup/reopen.json) |
| [天蓝釉小梅瓶](assets/vase/reference.jpg) | [52916](https://www.metmuseum.org/art/collection/search/52916) | [重开](assets/vase/report.json) |
| [建窑兔毫盏](assets/bowl/reference.jpg) | [48112](https://www.metmuseum.org/art/collection/search/48112) | [重开](assets/bowl/report.json) |
| [青铜觚](assets/gu/reference.jpg) | [42173](https://www.metmuseum.org/art/collection/search/42173) | [重开](assets/gu/report.json) |
| [青釉双弦纹瓶](assets/celadon/profile.png) | 原创设计 | [截面](assets/celadon/design.json) · [重开](assets/celadon/reopen.json) |
| [良渚玉璧](assets/jade/reference.jpg) | [42749](https://www.metmuseum.org/art/collection/search/42749) | [参数](assets/jade/section.json) · [重开](assets/jade/report.json) |
| [褐釉执壶](assets/ewer/reference.jpg) | [49208](https://www.metmuseum.org/art/collection/search/49208) | [参数](assets/ewer/section.json) · [重开](assets/ewer/report.json) |
| [带盖罐](assets/jar/reference.jpg) | [48726](https://www.metmuseum.org/art/collection/search/48726) | [参数](assets/jar/section.json) · [重开](assets/jar/report.json) |
| [竹节壶](assets/bamboo/reference.jpg) | [52898](https://www.metmuseum.org/art/collection/search/52898) | [参数](assets/bamboo/section.json) · [重开](assets/bamboo/report.json) |

[多视角参考照片](../edition03/references/)包括玉璧正反面、执壶三个角度、带盖罐开合和竹节壶七个角度。模型把玉璧两面及竹节壶的正反面照片用于贴图。其余照片供造型与颜色对照。展签列出馆方尺寸，报告分别给出可编辑工程和 GLB 的外包尺寸。褐釉执壶的馆录宽、径均为 114 mm，模型用该值约束腹部，计入柄和嘴后的总宽为 123.77 mm。带盖罐的馆录罐身高与模型合盖高也须分开比较。

## 文件结构与验证

[collection.js](collection.js) 列出展品与文件路径。通过 HTTP 浏览时直接读取 GLB。双击打开时按需加载同目录 `model.js` 中的同一份 GLB 数据，这样无需额外服务器或网络访问。[Three.js](https://github.com/mrdoob/three.js/tree/r180) r180 和所用组件的 MIT 许可保留在 [浏览器脚本](vendor/three-viewer.js) 头部。外部链接仅用于主动查阅馆藏来源。

离线文件缺失时会提示重新解压，避免误选同名模型。在提供 Web Crypto 的浏览器环境中，预览还会核对模型数据与图录内记录的 SHA-256 摘要。

维护者可在仓库根运行 `python3 -B -m unittest -v gallery.test_assets`，验证下载文件、贴图、离线副本和报告的对应关系。此项检查用到命令行 `zstd` 解压检查 Blender 文件。全套测试用 `python3 -B -m unittest discover -v`，还需 Blender、NumPy 和 Pillow。单独浏览图录无需这些依赖。
