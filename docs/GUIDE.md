# 从三栋楼到一座城

[回到安装页](../README.md) · [复制提示词](PROMPTS.md) · [找公开数据](DATA.md) · [进入 Three.js](WEB.md)

## 01　先让 AI 搭三栋楼

打开一个新的 Blender 文件，保留默认立方体，切换到顶部 **Scripting** 工作区。在文本编辑器点 **Open**，选 [first_block.py](../scripts/first_block.py)，再点 ▶ Run Script。鼠标放到 3D 视口中按 Home，或选 View → Frame All。右上角应该多出一个名为 City Lab · 01 的集合。

在脚本中找到 `[12, 24, 42]`，把 42 改为 60 再运行。最高的楼变高了，数量仍为 3，默认立方体还在。这一步值得先做，因为它同时验证了米制、物体归属和重复运行。

**把第一件小事交给 AI**

> 打开 scripts/first_block.py，只修改这个练习。把三栋楼改成五栋，楼高依次为 12、24、42、30、18 米。保持底面在 Z=0，中心间距 16 米，保留现有对象标记。先解释修改点，再给补丁。运行两次，确认只有五栋练习楼，其他模型没动。

如果助手只能聊天，粘贴脚本并要求它返回完整 Python，检查后在文本编辑器运行。能用终端的编程助手可在项目根目录运行下面介绍的 city.py。两种方式都不需要额外的 Blender 控制插件。

**为什么有效**　模型生成 Python，Blender 自带的 bpy 执行它。四个底角复制到屋顶高度，得到八个顶点。底面倒序、屋顶正序，每条边接一个侧面，一栋楼就闭合了。看懂一栋楼，便能把相同的规则应用到任意轮廓。

> 只在界面里运行这个入门脚本。其余建模脚本会建立全新场景，已限制为后台运行。先审查 AI 给出的文件访问和终端命令，别把含私人路径、令牌的报错直接发给别人。

## 02　用小样验证整条路线

先按[安装页](../README.md)建立虚拟环境。下文的 python 均指该环境的解释器。Windows 未激活环境时请直接使用 `.\.venv\Scripts\python.exe`。

```bash
python city.py demo fetch
python city.py demo prepare
python city.py demo render --stage day --cam bund
python city.py demo web
python city.py demo check
python city.py demo serve
```

前五条等价于 `python city.py demo`。最后一条另开本地服务，按 Ctrl+C 停止。demo 的 fetch 只在本机用固定随机种子生成练习街区。四座塔使用近似局部坐标，普通街区、道路和江岸是示意几何，别用这份小样查地址。

| 阶段 | 打开 work/demo 下的文件 | 如何判断通过 |
|---|---|---|
| fetch | data/raw/overture_buildings.geojson | 能读到带 Polygon 的 FeatureCollection |
| prepare | data/processed/stats.json | 楼栋数大于零，五类高度来源之和等于楼数 |
| render | renders/day_bund.blend 和同名 PNG | 左侧东方明珠，右侧三件套，底部有水 |
| web | web/data/manifest.json | tiles 有内容，地标 JSON 和二进制文件存在 |
| check | 终端 PASS | 建筑、三角面、索引、贴图和遮罩基本检查通过 |

只改仓库顶层的 scripts、web、shots。每次运行时 city.py 会把代码同步到工作目录。手动精修的 .blend 请另存到自定义目录，避免下次同名渲染覆盖。

## 03　把公开数据放在同一张坐标纸上

[上海数据路线](DATA.md)给出了下载入口和逐条命令。用经纬度确定一个点，用边界决定取多少数据，再投影到米。下表是仓库中的上海预设。

| 参数 | 数值 | 容易出错的地方 |
|---|---|---|
| 原点 | 东经 121.4998，北纬 31.2397 | 这是局部坐标原点，东方明珠另有坐标 |
| 西、南、东、北 | 121.43, 31.18, 121.57, 31.30 | Overture 用这个顺序，Overpass 用南、西、北、东 |
| 投影 | WGS84 → 以原点为中心的局部横轴墨卡托 | 把经纬度直接当米会严重变形 |
| 结果 | X 向东，Y 向北，Z 向上 | 范围约 13.35 × 13.31 公里 |

先运行 `python city.py shanghai render --stage outline --cam top` 看江岸、路和绿地，再摆楼。遇到整体偏移，先检查经纬顺序、坐标系及中心点。别靠移动整组建筑去硬对齐。

## 04　从鞋盒白模推到真实天际线

这几条命令都在 prepare 之后运行。首次练习也可将 shanghai 换为 demo。

```bash
python city.py shanghai render --stage flat --cam hero
python city.py shanghai render --stage gray --cam hero
python city.py shanghai render --stage day --cam hero
```

**flat** 把楼高统一设为 15 米，专看边界和穿插。**gray** 恢复高度，检查高楼分布。**day** 加材质、可见窗格、地标和树。保持相机不变，比换三个角度更容易发现错误。

[process.py](../scripts/process.py) 先排除地下轮廓，拆多面，修复无效多边形，保留面积大于 12 平方米的面。屋顶用 Earcut 三角化，沿外环及洞口拉墙。多个三角面共享楼栋编号，bFB 可从面追到楼。地图里一条记录可能有多个轮廓，计数不能理解为房产登记数。

### 缺少楼高怎么办

1. 优先用 height。只有 num_floors 时用层数 × 3.3 + 1 米估算。第一类统计包含这种换算。
2. 无可靠高度且占地小于 60 平方米的附属小屋，给 4–8 米的示意值。
3. 其余优先采样 GHSL。单元值大于 3 米才采用。占地小于 150 平方米乘 0.6，超过 4,000 平方米乘 0.8。
4. 缺失时找 400 米内至少 8 个已知样本取中位数，再退到全区中位数。全区都没有样本时用 18 米。
5. 对第 3、4 步的估值加固定种子的轻微变化，限制在 4–220 米。已知高楼和独立地标走其他路径。检查 how 数组可以区分五类来源。

一个街区的平均高度不等于某一栋楼的实际高度。若要做精确模型，应查权威尺寸，保留每次修正的来源。

## 05　让城市有地标、路面和树荫

先把普通模型留作对照，再加四座地标。

```bash
python city.py demo towers
python city.py demo render --stage dusk --cam bund --width 1440 --samples 40
```

在 scripts/lm 中，[pearl.py](../scripts/lm/pearl.py) 用轴线安排立柱、斜撑和球体，shtower.py 沿高度旋转收分的截面，jinmao.py 靠逐段退台形成塔冠，swfc.py 单独处理顶部开口。每个地标先在自己的原点建模，再由 manifest 放回城市。用顶视图检查有没有与周围楼块重叠。

**地面与树**　[ground.py](../scripts/ground.py) 把道路和闭合绿地画到三张同坐标纹理上。文件名保留 sat 前缀，实际是程序底图。process.py 在核心区按 7.5 米、外围按 15 米布置带轻微随机偏移的采样点，检查周边颜色，再用 2 米遮罩剔除道路、水体、建筑。候选点表示视觉植被密度，草坪也可能被选中。不要据此计算真实树木总量。

### 进阶　只细化近处

```bash
python city.py shanghai detail
python city.py shanghai render --stage dusk --cam core --width 1280 --samples 16
```

这一步会生成较大的网格和资产库。先关闭不用的程序，预留数 GB 空间。遇到内存不足先停在基础版，降低渲染分辨率只能省像素计算，不能消除几何本身的开销。

- [rings.json](../shots/rings.json) 定义两个矩形。内圈约 2.2 × 1.6 公里，外圈约 4 × 4 公里。近景有更深的窗洞、女儿墙、机房与立面分段。
- [gen_core.py](../scripts/gen_core.py) 读取屋顶和楼号，生成替换模型并记录被替换的楼。改变数据后不要沿用旧 ID。
- [gen_streets.py](../scripts/gen_streets.py) 根据路类和车道属性生成路面、标线、树和灯。使用当前上海预设，其他城市要先修改这里的坐标。
- [build_assets.py](../scripts/build_assets.py) 存独立资产。改动后重跑 render 才能在整座城市看到效果。网页使用轻量几何。

## 06　改相机、出图、排错

想看同一时间的不同角度，可用 **top** 查方向、**wide** 看全城、**hero** 看楼群、**bund** 看江面、**core** 看核心区、**street** 查近景。day、dusk、night 可切换光线。用小图筛选后再改到 1920 像素和 64 采样。

```bash
python city.py shanghai render --stage night --cam core --width 1920 --samples 64
python city.py demo render --stage gray --cam top --save-only
```

| 症状 | 先做这件事 |
|---|---|
| 找不到 Blender | 例如在 macOS 加上 `--blender "/Applications/Blender.app/Contents/MacOS/Blender"`，Windows 指到安装目录的 blender.exe |
| No module named bpy | 使用 city.py 入口。不要在普通 Python 里直接执行 build_scene.py |
| 找不到 numpy、shapely | 用同一个 python 执行 `python -m pip install -r requirements.txt` |
| GPU 错误 | 渲染命令加 `--cpu --width 640 --samples 4` |
| 地标不见了 | 看 stats.json 的 landmarks。匹配失败会用上海近似坐标。检查是否仍在 flat 或 gray |
| 换数据后楼错位 | 保留旧结果，把 work/shanghai 重命名，再按新配置从头生成 |
| 打开场景看不到建筑 | 选中相机视图，或在视口 N 面板把 Clip End 调到足够远，如 50000 m |
| 想单独选中某栋楼 | 大量楼已合并。在 bFB 中找到楼号对应的面，提取子网格，不要先把全部楼拆成对象 |

下一步读[网页搭建](WEB.md)。想继续改模型，可以一条一条使用[提示词练习](PROMPTS.md)。
