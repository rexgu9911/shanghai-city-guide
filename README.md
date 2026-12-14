# 用 AI 和 Blender 搭一座能走进去的上海

[单页阅读版下载](https://github.com/rexgu9911/shanghai-city-guide/raw/refs/heads/main/Full-Guide.html) · 下载后用浏览器打开，可离线阅读和复制命令。

**从三栋楼到陆家嘴，再把城市放进 Three.js。** 这里有完整的中文教程、可复制的提示词和可运行的 Python 与 JavaScript 源码。只用 Blender 就能做第一课，不买 AI 订阅也能跑通余下的代码。

![用本仓库的模拟街区、程序化地标和黄昏光照渲染的浦东天际线](docs/skyline.jpg)

*上图是离线练习的模拟街区。用真实建筑轮廓和路网，请走下方的上海路线。*

[下载源码 ZIP](https://github.com/rexgu9911/shanghai-city-guide/archive/refs/heads/main.zip) · [从零开始](docs/GUIDE.md) · [提示词](docs/PROMPTS.md) · [数据入口与署名](docs/DATA.md) · [English](docs/EN.md)

| 你想做的事 | 从这里开始 | 完成后能看到什么 |
|---|---|---|
| 让 AI 帮你操作 Blender | [第一课](docs/GUIDE.md) · [可运行脚本](scripts/first_block.py) | 3 栋楼，改一个数就能重新生成 |
| 第一次跑完整流程 | 下面的 demo | 可编辑 .blend、渲染图、可漫步网页 |
| 用真实上海轮廓 | [上海数据路线](docs/DATA.md) | 按公开数据生成的楼、路、江和绿地 |
| 让近处经得住放大 | [地标、立面与街道](docs/GUIDE.md) | 四座地标、窗框、屋顶、车道线 |
| 研究网页为何能跑得动 | [从网格到浏览器](docs/WEB.md) | 分块、远近细节、碰撞、昼夜切换 |

## 先跑一次

下载并解压，打开含 `city.py` 的文件夹，在这里启动终端。建议用 [Python 3.12](https://www.python.org/downloads/) 和 [Blender 5.2](https://www.blender.org/download/)。第一次安装依赖需要网络，demo 此后无需下载地图。Blender 用自己的内置 Python，下面的虚拟环境只负责普通脚本。

**macOS / Linux**

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python city.py demo
python city.py demo serve
```

**Windows PowerShell**（不必修改执行策略）

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe city.py demo
.\.venv\Scripts\python.exe city.py demo serve
```

浏览器打开 [127.0.0.1:8791](http://127.0.0.1:8791/)，按 **F** 下去走走，**N** 切换昼夜，**1–5** 换视角。终端按 Ctrl+C 停止服务。用 Blender 打开 `work/demo/renders/day_bund.blend`，按小键盘 0 看相机，F12 渲染。

**第二次挑战**　把下面的指令发给能访问项目文件的编程助手。Windows 下把后续命令里的 python 换成上面的虚拟环境路径。

> 先阅读 city.py 和 scripts/build_scene.py。保持白天工程不变，用 demo towers 生成四座地标，再用 demo render 以 dusk、bund、1440 像素和 40 采样另存黄昏工程。列出实际执行的命令和文件。如果不能运行，在这里给我可复制的命令，不要假装看到了结果。

## 这份工程的范围

我们用同一套米制网格分别生成 Blender 场景和轻量网页。上海预设包含专用地标和相机。底图由程序绘制，树与未知楼高是估计，地面按平面处理。真实数据要在本机下载。没有内置第三方影像、现成城市数据库或商业软件密钥。

原始代码和文档采用 [MIT](LICENSE)。Three.js 自带[独立许可](web/vendor/LICENSE)。地图数据、由其派生的参数和导出物另看[数据说明](docs/DATA.md)。示例用于学习和可视化，不用作导航或工程测量。
