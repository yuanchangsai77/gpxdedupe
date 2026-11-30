# 输入输出约定

## 输入 A：原始轨迹

UTF-8 NDJSON，一行一个对象；禁止跨行拼 JSON、禁止将不连续片段连成直线。

```json
{"activities":[96],"segments":[{"routePoints":[{"longitude":104.06,"latitude":30.67},{"longitude":104.07,"latitude":30.67}]}]}
```

| 内容 | 当前约定 |
|---|---|
| 坐标 | WGS84，经度 longitude、纬度 latitude，单位度 |
| 路线 | 每行一个路线；segments 是有序分段，每段至少两个有效点 |
| 活动类型 | activities 沿用现有数字编码；本交付道路规划固定使用 foot，不能据编码声称支持所有运动方式 |
| 路线编号 | 当前由入库分配内部整数编号；不保证保留调用方自定义编号，来源摘要用于追溯 |
| 时间和海拔 | 当前主入口不作为完整质量模型输入，不据此输出可靠速度或爬升结论 |
| 大小限制 | 单条最多 32 MiB、25 万点；异常记录可能被拒绝或记录为失败，必须检查入库摘要 |

当前没有新增 App/Cloud 接口契约，也没有“任意 GPX 直接输入”的保证。接收方如要求业务编号透传，应单独协商兼容映射，不应假设现有内部编号等于业务编号。

## 输入 B：已有项目数据库

本项目格式的 city.sqlite3，包含原始分段、路线状态、定义和可选重建几何。不能用任意 SQLite 代替。筛选入口以只读方式访问；缺少重建结果时只能选择原始或隐藏，不能自动生成道路重建。

新的重建还需要本地 GraphHopper foot 服务、完整范围路网、路网版本和计算预算；已有库重新筛选无需规划器。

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
