# 公开数据从哪里来

[安装](../README.md) · [建模](GUIDE.md) · [网页](WEB.md)

## 上海预设的最短路径

先解压并按首页创建 Python 环境。在仓库根目录执行。Windows 未激活虚拟环境时，用 .\.venv\Scripts\python.exe 替代 python。建议先跑 demo，确认本机能调 Blender。

```bash
python -m pip install -r requirements-map.txt
python city.py shanghai fetch
python city.py shanghai prepare
python city.py shanghai render --stage day --cam bund
python city.py shanghai web
python city.py shanghai check
python city.py shanghai serve
```

除依赖和公开地图下载外，计算都在本地。服务仅绑定 127.0.0.1，浏览器打开 [localhost](http://127.0.0.1:8791/)。运行时工作目录为 work/shanghai。直接用 `python city.py shanghai` 可以串起 fetch 到 check。网络慢时分步更便于找问题。

## 四个公开入口

| 要解决的问题 | 数据和官方地址 | 脚本如何使用 |
|---|---|---|
| 哪儿是路、绿地和江面 | [OpenStreetMap](https://www.openstreetmap.org/) · [Overpass Turbo](https://overpass-turbo.eu/) · [公共实例使用指引](https://dev.overpass-api.de/overpass-doc/en/preface/commons.html) | [fetch_osm.py](../scripts/fetch_osm.py) 取 roads、green、water，按层缓存原始 JSON |
| 建筑底面是什么形状 | [Overture Maps Explorer](https://explore.overturemaps.org/) · [Python 客户端](https://docs.overturemaps.org/getting-data/overturemaps-py/) | 使用 buildings 主题的 building 类型，导出 GeoJSON。已融合多种来源，不再把一整份 OSM 建筑叠上去 |
| 楼大概多高 | [欧盟 JRC GHS-BUILT-H R2023A](https://human-settlement.emergency.copernicus.eu/ghs_buH2023.php) · [原始瓦片目录](https://jeodpp.jrc.ec.europa.eu/ftp/jrc-opendata/GHSL/GHS_BUILT_H_GLOBE_R2023A/GHS_BUILT_H_ANBH_E2018_GLOBE_R2023A_54009_100/V1-0/tiles/) | [fetch_height.py](../scripts/fetch_height.py) 取 2018 年 ANBH 产品，100 米格网，ESRI:54009，上海预设用 R6_C30 |
| 地表有多高 | [AWS Terrain Tiles](https://registry.opendata.aws/terrain-tiles/) · [来源和署名](https://github.com/tilezen/joerd/blob/master/docs/attribution.md) | 可选 `python city.py shanghai dem`，读取 Terrarium 瓦片并输出 dem.npy 和元数据。来源随区域变化 |

**楼高和地形是两种数据。** 楼高从地面往上量，地形给地面本身的高程。当前上海主路线按平地搭建，dem 只做独立练习，不会自动改变主场景。若改成山城，先把 DEM 重投影到同一米制网格，处理空值，取每栋楼底面的基准高程，再处理道路、桥和水面的相对高度。只抬地面会埋楼。

### 自己核对一小块数据

在 Overpass Turbo 打开编辑区，粘贴下面的查询，运行后看江岸附近的道路。这里特意选用小框，给人检查位置用。不要把这一个图层当全城数据。

```text
[out:json][timeout:40];
way["highway"](31.235,121.490,31.244,121.505);
out body geom;
```

要手动抓取完整的建筑，在安装地图依赖后执行下列命令。确保 work/shanghai/data/raw 已由 fetch 创建。已有完整文件时跳过，不要反复请求。

```bash
overturemaps download --bbox=121.43,31.18,121.57,31.30 -f geojson --type=building -o work/shanghai/data/raw/overture_buildings.geojson
```

要固定版本，按客户端 `overturemaps download --help` 的 release 选项指定可用版本，同时记录下载日期、版本、边界和来源。默认请求当前可用版本。Overpass 返回 429 或服务器超时，保留已成功的层，稍后再试。大范围或重复使用应改用合适的区域提取包或自建服务。不要并发轰炸公共实例。

## 用自己的结果复核

本机用已有上海原始数据缓存重建的结果如下。数字用于核对数量级，更新后的数据库、树位规则和自定义边界都会改变结果。下面两条命令可检查自己的结果。

```bash
python -m json.tool work/shanghai/data/processed/stats.json
python city.py shanghai check
```

| 检查点 | 这次重建的结果 |
|---|---:|
| 基础建筑轮廓 | 98,753 |
| 自带高度或由楼层换算 | 2,622 |
| GHSL 参与估算 | 77,291 |
| 邻近中位数 / 全城中位数 / 小屋 | 4 / 140 / 18,696 |
| 建筑三角面，未计地标等 | 1,493,625 |
| 网页楼栋分块 | 225 |
| 程序底图生成的基础树位 | 54,633 |
| detail 处理的近景楼 | 7,080 |

**查错例子**　如果楼数翻倍，先查是不是把两个建筑全集相加。如果江面消失，检查 osm_water.json 是否包含闭合外环和多边形关系。楼高图整片一样时，先核对变换矩阵、无效值、格网有没有覆盖边界。下载失败留下的损坏缓存要先移出 raw，再单独补取。

## 想换一座城

本仓库默认是上海。先复制一份仓库，用一个街区验证自己的思路。需要一起改动的地方有以下几处。

1. 在 config.json 设新的原点和边界。确保使用同一坐标基准。新边界要覆盖兴趣点。
2. 在 process.py 移除上海专用的地标名称、坐标兜底、清场范围和外滩着色。相应修改 build_scene.py 的四个地标调用以及网页对 pearl 的依赖。先让地标列表可以为空。
3. 检查 GHSL 是否跨瓦片。现有脚本只取原点所在的一块。跨界时要拼接多个栅格，不能把越界坐标都夹到边缘。调整 ground.py 的底图范围。
4. 重设相机、网页落点、街道投影和细化矩形。先看 top，再看近景。不要复用旧城市的 work、manifest 或替换编号。

## 对外分发前的署名清单

- [OSM 版权说明](https://www.openstreetmap.org/copyright) 和 [OSMF 署名指引](https://osmfoundation.org/wiki/Licence/Attribution_Guidelines) 说明署名与 ODbL。脚本中的部分上海地标参数也参考了 OSM 的建筑标注。
- [Overture 按主题列出的许可和来源](https://docs.overturemaps.org/attribution/) 将 Buildings 主题列为 ODbL。保留下载批次和具体贡献方信息。不要只写一个影像提供商的名字就当整层已获许可。
- GHSL 使用时按[产品页](https://human-settlement.emergency.copernicus.eu/ghs_buH2023.php)标明数据集、版本、年份与欧盟委员会联合研究中心。使用高程时另附 Terrain Tiles 实际来源。
- 程序底图由几何生成。若加入航片或卫星图，先核对授权范围是否包含下载、提取、生成纹理和再分发。本仓库不附带这些影像。
- [ODbL 正文](https://opendatacommons.org/licenses/odbl/1-0/) 对数据库与作品有不同要求。公开导出数据、可提取的模型或网站前，分别核对署名、许可、衍生数据库及提供数据的义务。另核对发布地适用的地图发布要求。仓库的 MIT 仅覆盖作者有权许可的代码及文档。

**署名起稿**　按实际使用的来源补全括号部分，保留能点击的来源及许可链接。默认网页角标是本地学习示例。

> © OpenStreetMap contributors · https://www.openstreetmap.org/copyright · Overture Maps Foundation, Buildings [release and applicable contributors] · https://docs.overturemaps.org/attribution/ · ODbL 1.0 · European Commission, Joint Research Centre, GHS-BUILT-H R2023A, ANBH 2018. Building heights and vegetation are modeled estimates.
