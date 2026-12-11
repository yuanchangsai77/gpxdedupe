# 输入输出约定

## 输入 A：原始轨迹

UTF-8 NDJSON，一行一个对象；可直接读取gzip压缩版本，偏移与记录摘要以解压后的原始字节为准。禁止跨行拼 JSON、禁止将不连续片段连成直线；gzip不改变内部格式要求。

```json
{"activities":[96],"segments":[{"routePoints":[{"longitude":104.06,"latitude":30.67},{"longitude":104.07,"latitude":30.67}]}]}
```

| 内容 | 当前约定 |
|---|---|
| 坐标 | WGS84，经度 longitude、纬度 latitude，单位度 |
| 路线 | 每行一个路线；segments 是有序分段，每段至少两个有效点 |
| 活动类型 | activities 沿用现有数字编码；本交付道路规划固定使用 foot，不能据编码声称支持所有运动方式 |
| 路线编号 | 当前由入库分配内部整数编号；不保证保留调用方自定义编号，来源摘要用于追溯 |
| 时间和海拔 | v4.3 完整业务输出保留原始字段，并按可核验观测计算指标；缺失输出 null 及原因，详见 BUSINESS_OUTPUT.md |
| 大小限制 | 单条最多 32 MiB、25 万点；异常记录可能被拒绝或记录为失败，必须检查入库摘要 |

普通历史入口没有“任意 GPX 直接输入”的保证，不应假设内部编号等于业务编号。经确认，新增的 incremental upgrade 输出在保留 route_id 的基础上添加 routeid，取原始记录 topRouteId，保留字符串/整数类型；需使用 prepare 从原始文件校验并建立独立缓存。缺少编号或证据不一致时明确报错，不使用内部编号冒充业务编号。

## 输入 B：已有项目数据库

本项目格式的 city.sqlite3，包含原始分段、路线状态、定义和可选重建几何。不能用任意 SQLite 代替。筛选入口以只读方式访问；缺少重建结果时只能选择原始或隐藏，不能自动生成道路重建。

新的重建还需要本地 GraphHopper foot 服务、完整范围路网、路网版本和计算预算；已有库重新筛选无需规划器。

## 输出 0：routes.ndjson（v4.3 完整业务数据）

每条最终入选路线一行完整原格式 JSON，保留原始路线和分段字段，并更新最终几何。新增 route_metrics 提供总距离、爬升、下降、总时长、均速及缺失原因；_route_density 提供最终采用 original/rebuilt 的标识和追溯信息。原业务统计键通过 --business-fields 明确路径和单位后同步，不猜测未知字段。完整配置和缺失/逐点观测政策见 [BUSINESS_OUTPUT.md](BUSINESS_OUTPUT.md)。此文件与 selected_routes.ndjson 决策清单不同，业务接入优先使用此文件。

## 输出 1：routes.geojson

WGS84 FeatureCollection；每条入选路线一个 MultiLineString 要素，保留分段、原始顺序和完整存储几何。允许空集合，不能将空集合本身视为运行失败。

| 属性 | 含义 |
|---|---|
| route_id | 输入项目库内部路线编号 |
| geometry_kind | original 原始，或 rebuilt 重建 |
| reason | 本次选择理由；展示文本，不作为稳定枚举码解析 |
| source_sha256 | 关联原始证据摘要 |
| road_graph_version | 重建使用的图版本；原始为 null |
| algorithm_version | 重建算法版本；原始为 null |
| navigation_verified | 当前固定 false，不代表导航认证 |

增量升级输出新增 properties.routeid，保留全部旧属性。高程处理不改变经纬度、分段、点数及最终入选集合；某条路线所有点均能取得有效高程时输出[经度,纬度,高程]，只要有未解决点，整条路线仍输出二维坐标，并在report.json.enrichment统计缺失。高程单位为米；原始测量、OSM ele、DEM的垂直基准与精度需由数据持有人核对，空间插值不代表重新测量。缓存只读复用原结果库，不重新规划或选择。

增量升级的decisions.csv和selected_routes.ndjson同样添加routeid。输出为独立目录，先确认run-state.json为succeeded。高程缓存、关键点缓存是内部辅助库，不是App/Cloud接口。

v4海拔默认优先20米范围匹配，再扩大到最多80米；仅对同一输出分段中长度≤100米、高差≤20米且平均坡度≤0.3的内部缺口做线性插值。高度冲突不强补、不跨分段或外推端点。报告区分直接匹配、扩大范围、插值和仍缺失；高覆盖不等于实测精度。批量区域配置和gzip支持范围详见INCREMENTAL.txt。

## 输出 2：decisions.csv

每条输入项目库路线一行，含未入选路线。UTF-8 BOM；以 CSV 解析器读取，不按逗号手动拆分。核心列：route_id、selected（1/0）、geometry_kind（original/rebuilt/none）、reason。另有低密度长度/比例和独有覆盖指标供审查；以文件表头为准，接收方只读取所需列。

“可用重建”不等于“最终入选”。review 有几何可用，但仍可能因密度归属或独有覆盖不足不入选。原始证据异常也可能不入选。

## 输出 3：report.json 与运行状态

report.json 含 total 输入库路线数、exported_routes 最终导出数、thresholds 各阈值统计、参数、delivery_version、source_mode、delivery_elapsed_s 和 artifacts。阈值统计中 original/rebuilt/hidden 对应原始入选/重建入选/隐藏数；不能把全部阈值结果相加。

run-state.json 是读取结果前的必要状态检查。正常返回退出码 0 且 state=succeeded 才读取本轮输出；failed 表示失败，running 可能是执行中或中断。旧 report.json 不能证明本轮成功。不保证每个文件作为一组原子替换，交付前不得并发读取写入中的目录。

## 可选输出

final-routes.html：仅最终入选路线，适合演示和点击检查。
index.html：全量密度与策略对比，文件较大，不作为 App 加载方案。
其余数据库、缓存、policy 文件和 NDJSON 辅助清单留给离线续跑和排查，不属于必须接入的业务格式。
