# 完整业务路线输出

v4.3 在普通 `delivery` 和增量 `upgrade` 中新增 **routes.ndjson**：每条最终入选路线一行完整业务 JSON。保留原始路线、分段元数据和业务编号，不再要求下游从 GeoJSON 另行拼回业务对象。原来的 selected_routes.ndjson 仍是决策清单，不是完整业务数据。

## 输出与计算口径

- `segments[].routePoints` 对应本次最终采用的几何；不跨分段连接。
- 原始路线、或与原始点严格同序同坐标的重绘分段，保留原始逐点属性。真正改变采样的重绘分段无法可靠对应心率、时间等逐点观测：保留该分段点属性字段集，但不可信的值为 null，绝不最近点搬运或编造观测。
- 不足两个点的原始短分段保留原样，在 `excluded_source_segment_indices` 列出，不参与最终几何和统计。
- `route_metrics` 在业务记录和 GeoJSON `properties` 中提供同一套计算结果：

| 字段 | 单位与口径 |
|---|---|
| total_distance_m | 米，DistanceCalc Haversine 球面距离（R=6371009），各最终分段分别求和，不加间隙、不计高差 |
| elevation_gain_m | 米，高程完整时按 AscentCalc（EMA 0.3、5 米阈值）累计爬升，每段独立 |
| elevation_loss_m | 米，高程完整时按同一 AscentCalc 累计下降，每段独立 |
| total_duration_s | 秒，优先使用显式映射的原始总时长；否则逐段累加原始点 timestamp 的首尾差 |
| average_speed_mps | 米/秒，最终距离除以上述原始时长；不是点速度平均，也不是规划器 ETA |

原始 timestamp 必须是带时区的 ISO8601 字符串，每个有效分段全部点须存在且不倒序。数值时间戳不猜秒/毫秒。总时长无法确定、倒序或非法时为 null；零时长均速为 null。缺高程则爬升/下降为 null，不以零代替。`completeness`、`unavailable_reasons`、`sources` 解释每项结果。

爬升/下降自 v4.4 起使用提供的 AscentCalc 默认算法：EMA 系数 0.3、5 米严格阈值、趋势累计；每个分段重新初始化，末尾未接受高差不强补。距离使用 DistanceCalc 的 Haversine 球面距离，半径 6371009 米。只替换业务输出统计，不修改规划、匹配和密度筛选使用的 geometry.py。route_metrics.calculation_policy 记录公式、参数和版本（business-routes-2）。这些算法对采样密度敏感，不提供额外的海拔精度认证；不能因滤波后爬升为零就认定真实地形无起伏。增量流程的插值/平滑估计仍是估计，不是实测；GeoJSON 的 elevation_estimates 继续标记平滑估计。缺少时间证据的时长与均速仍返回 null，不猜单位。已有 v4.3 完整缓存可直接复用，使用新程序 upgrade 到独立目录即可，无需重新 prepare、规划或筛选。未显式映射的原业务字段继续保留原值。

`_route_density` 保存 `internal_route_id`、`geometry_kind`、`source_sha256` 和业务输出版本。用 geometry_kind=rebuilt 统计最终实际采用重绘的路线。原记录已经含 `route_metrics` 或 `_route_density` 时明确失败，不覆盖原业务命名空间。

## 原业务统计字段同步：显式映射，不猜键名与单位

仓库不含真实业务接口的完整 schema，无法安全猜测 `distance` 等字段代表米还是公里、`duration` 是秒还是毫秒。默认保留全部未知字段，不擅自覆盖；最终标准指标总在 route_metrics 中。**如需原有统计键也反映新几何，交付运行者必须提供一次字段映射**，下游不需要计算。未映射的历史统计仍是原始值；`route_metrics.field_sync` 明确标记同步范围，不能把默认输出宣称为任意业务 schema 的统计全量同步。

参数 `--business-fields` 指向 UTF-8 JSON，示例文件为 `examples/business-fields.example.json`。键为五个标准指标，值含 `path`（对象点路径，不支持数组）和 `unit`。允许单位：距离/高差 m、km；时长 s、ms、min、h；速度 m/s、km/h。映射的时长既是输入来源也是输出目标；缺失或非法时明确 null，不悄悄改用其他时长口径。路径不得重叠、跨越非对象或覆盖结构化元数据。

示例映射对应包内合成 `examples/business-route.ndjson` 的 summary 字段，不代表真实业务字段约定。请按真实 schema 修改。

## 已有结果升级（不重绘、不重选）

```bash
python -m route_semantics.incremental prepare --database work/routes.sqlite3 --cache work/incremental.sqlite3 --source-root data
python -m route_semantics.incremental upgrade --database work/routes.sqlite3 --cache work/incremental.sqlite3 --existing-output work/final-result --output-dir work/final-result-v4.3 --business-fields route_semantics/examples/business-fields.example.json
```

旧缓存也应重新运行 prepare：它为现有缓存补全完整原始记录，复用重绘缓存。源文件偏移和 SHA256 必须一致；源文件迁移时可用 --source-root 或 --source-map。准备后完整记录持久化在独立缓存的 source_records 中；新入库同时保存到主库 route_records。主库旧版缺记录时普通导出可按原始位置核验恢复；没有原始记录和可用缓存时明确失败，不能只输出部分属性冒充完整结果。

## 新入库后直接交付

```bash
python -m route_semantics.city_pipeline ingest --source route_semantics/examples/business-route.ndjson --database work/business.sqlite3
python -m route_semantics.delivery --database work/business.sqlite3 --output-dir work/business-result --business-fields route_semantics/examples/business-fields.example.json
```

batch 清单支持 `business_fields` 内联映射对象或映射文件路径（相对清单所在目录）。业务输出版本和映射纳入恢复指纹；旧完成区域会升级输出，仍复用规划/筛选。结果完成判据仍为退出码 0 且 run-state.json.state=succeeded，不能并发读取生成中的目录。routes.ndjson 与 routes.geojson 的入选顺序/数量一致。
