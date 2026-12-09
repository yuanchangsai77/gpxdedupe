# 开放地理实体数据源调研与覆盖验证

独立研究目录，不改变现有路线算法和业务接口。当前工作是用真实下载数据验证来源价值，尚未建生产融合库。原始获取快照主要为 2026-12-04，后续处理不会自动将其变为最新数据。

先读 [选型建议](reports/recommendation.md)、[完整报告](reports/data_source_research.md)、[统计口径](reports/methodology.md) 与 [许可分析](reports/license_analysis.md)。地图入口是 [visualization/index.html](visualization/index.html)，可在本地浏览器直接打开，核心数据与 Leaflet 均为本地文件；联网 OSM 底图默认关闭。原始属性按需加载本地分块，避免首次打开时加载全部嵌套属性。

## 可交付文件

| 文件 | 内容 |
|---|---|
| reports/data_source_research.md | 官方来源目录、实际快照与覆盖证据、限制 |
| reports/data_source_comparison.csv | 27 项来源/产品横向比较；未确认字段 UNKNOWN |
| reports/regional_coverage.csv | 十研究区 × 六来源（含新增成都）；具名分类候选、核心户外、几何、面积、语言与质量指标 |
| reports/category_coverage.csv | 一对多映射类别统计；类别计数不可相加为独立地点 |
| reports/incremental_coverage_vs_osm.csv | 待核验新增及名称、类别、几何、层级增益候选 |
| reports/source_overlap.csv | 同范围候选重叠，非已去重真实实体重叠率 |
| reports/provenance_summary.csv | Overture 实际上游出现次数，识别共同 OSM/Foursquare/ATP 来源 |
| reports/candidate_matches.csv | 可追溯逐条匹配候选 |
| reports/manual_review_queue.csv | 按区域、来源、状态分层的待人工复核队列 |
| reports/wikidata_semantic_sample.csv | 有偏的 OSM 关联语义样本，不外推区域覆盖率 |
| reports/license_analysis.md | 商用、数据库与来源保留义务 |
| reports/schema_proposal.md | 建议的数据结构与字段级溯源；未部署 |
| reports/recommendation.md | 核心/补充/暂缓来源及下一轮实验 |
| reports/download_manifest.jsonl | 下载地址、日期、体积、哈希及失败记录 |
| reports/overture_queries.jsonl | 分区与行组查询耗时、体积和错误 |
| reports/resource_usage.json | 实际磁盘/网络日志口径及未测指标 |

**effective_entities 是规则筛选后的具名来源记录候选，不是人工确认的独立真实地点。未匹配候选不等于确认新增；无数据和无法获取均为 UNKNOWN，不写零。** 道路段、父子园区、公园点面副本均需后续实体级复核。

## 重现

Python ≥3.11。本机已有独立 `.venv`（不纳入提交），正式依赖固定在 requirements.lock.txt；浏览器验收为可选依赖。

```bash
cd poi-research
uv venv --python 3.11 .venv
uv pip install --python .venv/bin/python -r requirements.lock.txt
# 有本地缓存时全部离线重算
.venv/bin/python scripts/run.py
# 显式允许联网重新获取缺失文件；已有缓存复用，不自动刷新快照
.venv/bin/python scripts/run.py --download
.venv/bin/python -m unittest discover -s tests -v
```

可分别运行 scripts/download、parse、compare 下脚本。更新时将新快照放入独立数据目录再运行；不要覆盖旧原始文件而仍沿用旧 manifest。当前下载器默认复用缓存，不声称已实现所有来源自动增量同步。OSM、GeoNames 的上游增量机制已记录；生产增量入库不在本阶段实现。

## 范围、资源与失败恢复

配置采用 JSON 兼容 YAML，使用统一 WGS84 椭球面积。深圳四个框裁至实际 OSM 市界，勃朗峰和纽约分别裁至已获取的法国及纽约州提取范围，避免把未下载跨境部分当成 OSM 缺失；其他框均明确为研究框。研究范围不是公园或步道真实边界。所有来源再按同一几何相交过滤，不用点缓冲区推导边界。

大文件在下载前进行 HEAD 体积检查，单个 PBF 上限 1 GB，国家 GeoNames 文件上限 250 MB。Overture 使用 STAC 文件范围与行组 bbox 过滤，缓存 1 MiB HTTP Range 块，单轮 Range 网络预算 2 GB，失败支持重试和复用已完成块。连接公共 S3 不需要云计算作业或账户密钥；仍会产生本机网络和磁盘占用。

下载前确认 data/raw 所在磁盘空间。OSM 使用磁盘节点位置索引，正常完成后删除；异常遗留的 .locations/.part 不应当作有效数据。PBF 原始与标准化输出分离，处理日志记录无法解析的几何。PyArrow 分区仅完成 bbox 初筛，统计前仍执行真实几何相交。

Overpass 端点未完成查询后切换了 Geofabrik；DuckDB 的 HTTP 扩展获取失败后采用 PyArrow Range，不隐瞒回退。Foursquare 最新路径要求 Portal 令牌，旧公开 release 前缀为空；本阶段未代用户注册或接受商业合同。Transportation 两个超时研究区按不可用记录，不以零推断覆盖。

data/raw、data/normalized、data/samples、虚拟环境和缓存均忽略版本管理。地图 data_*.js 是可重建的大型派生产物，同样不纳入版本管理。报告、配置、代码和公开来源统计表用于审查。逐路线业务编号、标签明细及人工审核表仅保留在本地。代码、配置与研究报告纳入版本管理；未上传用户轨迹。

## 可选浏览器验收

安装 requirements-validation.lock.txt，并按 Playwright 官方安装方式准备 Chromium。tests/browser_smoke.py 可通过 POI_BROWSER 指定本地浏览器；系统共享库需由运行环境提供。本次仅把缺失共享库解压到 .cache/browser-libs，没有修改系统安装。验收结果见 reports/browser_validation.json，截图见 reports/map_screenshot.png。

单区修正可运行 `.venv/bin/python scripts/compare/coverage.py --region new_york`，其余区域的表行保留；随后重新生成上游统计、地图和报告。`scripts/compare/check_extents.py` 核对研究掩膜与缓存提取范围；source_overlap.csv 对不可用的来源对保留 UNKNOWN 行。


当前地图默认区域为成都研究框：103.5–104.6°E、30.3–31.15°N，覆盖中心城区及部分周边，不等于完整成都市行政区。历史九区保留在下拉列表。成都复用四川 OSM / 中国 GeoNames 缓存，Overture 沿用固定发布版本，以保持快照比较一致。

成都本轮范围、来源状态和复现步骤见 [chengdu_validation.md](reports/chengdu_validation.md)。


最终入选路线已叠加至现有地图：支持三类地点关系、原始/重绘及研究框筛选、业务编号搜索、完整路线与地点证据查看。见 [路线关联结果](reports/route_label_results.md) 和 [算法与复现说明](reports/route_label_methodology.md)。所有标签仍待人工复核。


## 当前交付与版本管理边界

当前为十个研究区、六来源、60 个覆盖单元。已完成 39 项离线检查和路线地图浏览器验收；727 条入选路线有至少一种原始轨迹支持的地点关系，298 条有主要地点证据。它们仍是待人工核验的算法结果，准确率 UNKNOWN。

本地地图所需的 `data_*.js`、`routes_chengdu*.js` 和原始/标准化数据不进入 Git；提交不会删除本机已有文件。新检出工作区需要先按上述步骤取得数据并运行统计、地图脚本，再用 `scripts/compare/tag_routes.py --routes <最终路线文件> --original-database <原始路线库>` 生成路线叠加。没有授权轨迹输入时不能复现路线关联结果。`reports/route_label_coverage.csv`、`route_label_review_queue.csv` 含逐路线业务编号，也仅保留本地；版本库保留算法说明、汇总结果与验收结论。
