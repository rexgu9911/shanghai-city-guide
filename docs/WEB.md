# 让同一座城市在 Three.js 中跑起来

[建模教程](GUIDE.md) · [提示词](PROMPTS.md)

## 先跑再拆

完成 demo 后，执行下列命令。真实上海把 demo 换成 shanghai。若已经运行过 all，可直接 serve。

```bash
python city.py demo web
python city.py demo check
python city.py demo serve
```

用桌面浏览器打开 [本地页面](http://127.0.0.1:8791/)。不要双击 HTML。端口冲突用 `python city.py demo serve --port 8792`，再打开对应端口。服务只暴露生成的 web 目录。

![本机运行的 Three.js 练习街区](browser.jpg)

| 操作 | 看什么 |
|---|---|
| 拖动鼠标，W/A/S/D，Q/E，Shift | 转头、前后左右、下降上升、加速 |
| 1 / 2 / 3 / 4 / 5 | 全景、江边、近塔、街面、另一侧 |
| F / N / O | 飞行与步行、昼夜、自动环绕 |
| L / R / H | 查看远近分级、切换像素倍率、隐藏面板 |

## 数据怎么过来

1. [export_web.py](../scripts/export_web.py) 读取与 Blender 相同的 city.npz。普通楼、路和水面不需要先渲染成图片。以一栋楼为例，点 (100, 200, 80) 在网页里变成 (100, 80, −200)。高度移到 Y，北方指向负 Z。
2. [build_scene.py](../scripts/build_scene.py) 的 --export-landmarks 计算地标的世界坐标，把轻量模型导出为 landmarks.bin 和 landmarks.json。复杂的 Blender 节点材质、精细立面和所有街道摆件不会自动进入网页。
3. [index.html](../web/index.html) 通过 import map 把 three 指向本地 r160 模块。[app.js](../web/app.js) 建相机和场景，加载 manifest，按字节偏移从 .bin 还原位置、颜色和索引。浏览器使用自己的材质着色。参阅 [Three.js 安装文档](https://threejs.org/manual/pages/installation.html)。
4. 每个街区是一个批次。楼栋顶点在块内量化为 16 位，读取时用 lo 和 span 复原。索引根据顶点数选 16 或 32 位。出现尖刺先检查缓冲区字节偏移和索引类型，不要用提高分辨率掩盖问题。

## 动手做一个机位

在仓库根目录的 web/app.js 找到 VIEWS，照着已有条目在对象内新增这一行。第一组三个数是位置，第二组是目标。

```js
6: [[-1100, 380, 870], [30, 180, 210]],
```

重启 serve 来同步代码，刷新网页后按 6。若想验证你改的正是这个机位，把位置第二个数从 380 改成 700，镜头应该升高。不要改 work 里的副本。

## 为什么远处可以少画

- 楼栋按中心分进 1 公里方块。在每块里按高度乘以占地面积平方根降序排列，重要的楼排在前面。
- 在 [updateLOD](../web/app.js) 中，距离小于 2.6 公里的块画全部楼，2.6–6 公里约画前 40%，更远约 12%。这两个百分比按楼数截断，实际保留的三角面比例会不同。距离计算也计入一半相机高度。
- 每 6 帧更新绘制范围。连续统计窗约半秒，低于 40 FPS 时逐步降低像素倍率，高于 57 FPS 再回升。手动设定倍率时自动调节暂停。
- 这里先加载完整建筑文件，然后改变绘制范围。若首屏下载太慢，要把块做成独立文件，再加请求队列、缓存与卸载。只改 drawRange 不会减少下载字节。

## 步行和排错

导出器将屋顶投影为每格 4 米的黑白图 collide.png。步行先查下一位置是否占用，遇到墙就限制运动。它没有精确模拟台阶、桥下空间、室内或水岸边界。

按 2，等视角稳定，在浏览器开发者工具 Console 输入 `window.__city.stats()`，记录 tris、calls、ratio、fps。保持窗口大小、视角和设备相同，再改一个阈值比较。不要把加载时的初始值当性能测试结果。

黑屏先检查 WebGL、Network 中的 404 和 Console 的第一条错误。若 web/data 缺文件，按 prepare → web → check 的顺序重做。二进制错位时核对同一批次的 manifest 和 bin，清理浏览器旧缓存。不要把本机服务直接绑定到公网。
