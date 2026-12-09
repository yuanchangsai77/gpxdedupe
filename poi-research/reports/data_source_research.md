# 开放地理实体与 POI 数据源调研及覆盖验证

生成时间：2026-12-09T01:47:47.709436+00:00。数据获取主要发生于 2026-12-04；成都 Overture 样本于 2026-12-08 补充获取，沿用同一固定发布版本，OSM / GeoNames 复用已有快照。之后的本地处理不意味着数据已自动刷新。OSM 数据时刻为 2026-12-03T23:00:51Z；Overture 为 2026-11-18.0，schema 2.0.0；GeoNames 为 2026-12-04 国家文件。结论只对这些实际快照及研究区成立，不称为发布当日最新数据。

## 结论与证据等级

已完成 27 个数据源/产品的官方证据目录、OSM 五个区域 PBF 与 10 个研究区的解析、GeoNames 六国完整国家文件解析、Overture 三个主题内六个相关类型的实际区域读取，以及 16 个 OSM 链接的 Wikidata 实体样本。Overture 共 60 个区域/类型任务，成功 58，失败 2。失败原因见 overture_queries.jsonl，不以零记录代替失败。Foursquare 当前官方访问方式需要 Portal 访问令牌；公开旧 S3 release/ 前缀实际 KeyCount=0。因此其独立区域覆盖、与 Overture 的精确重复率及当前完整产品授权为 UNKNOWN。

OSM 适合做真实线面与户外基线，GeoNames 是地名候选补充，Overture Places 是点位候选补充；Overture Base/Transportation 不应因来自另一个发布渠道就被当作独立采集库。尚无证据证明某个来源在全球“有效独立户外地点”上全面优于 OSM。下表可以回答规则筛选后的候选丰富度，不能绕过质量与来源审核。

**当前不能给出经独立人工核验的“OSM 不存在的新增真实地点”总数，该指标为 UNKNOWN。** 所有未匹配计数均为待核验候选；候选数不是真实地点数，不是召回率，也不是可直接入库数量。

## 测试范围和可比性

所有来源使用 configs/regions.yaml 中同一研究几何和 WGS84 椭球面积。深圳及三个子框裁至 OSM 市界，排除香港；这是深圳部分研究区，不是全市普查。勃朗峰统一裁至实际法国提取范围，纽约亦裁至纽约州提取范围，避免跨境或跨州下载缺口造成假增益。蒙顶山和川西等无可信景区边界时保留明确研究框。研究框不是真实公园、绿道或山体边界；重叠区域不可求和。完整定义、匹配阈值和误差风险见 [methodology.md](methodology.md)。

## 实际核心户外候选丰富度

以下为 core_outdoor_entities：要求具名、几何有效、命中分类白名单，排除 OTHER、行政区、聚落和命名道路。完整 effective_entities 仍保留后三者供区域命名与道路检索。道路段数、点面副本和不同来源记录均未当作已去重真实地点。

| 研究区 | OSM | Overture Places | Overture Base | Overture Transportation | GeoNames |
|---|---|---|---|---|---|
| 成都研究框（中心城区及周边，非全市边界） | 3,083 | 253 | 1,826 | 263 | 45 |
| 深圳市研究框（裁至 OSM 市界） | 5,231 | 544 | 2,392 | 1,710 | 51 |
| 深圳湾公园研究框 | 258 | 67 | 74 | 69 | 0 |
| 大沙河绿道研究框 | 502 | 53 | 185 | 160 | 3 |
| 梧桐山研究框 | 607 | 21 | 267 | 237 | 3 |
| 蒙顶山研究框 | 34 | 4 | 11 | UNKNOWN | 0 |
| 川西山区研究框 | 775 | 79 | 567 | 62 | 33 |
| 纽约研究框（裁至纽约州提取范围） | 7,563 | 15,705 | 1,361 | UNKNOWN | 1,246 |
| 阿尔卑斯勃朗峰法国侧研究区 | 1,270 | 445 | 673 | 346 | 138 |
| 赫尔辛基研究框 | 5,945 | 3,381 | 3,385 | 746 | 428 |


* 表中 UNKNOWN 表示缺失数据或失败，不表示当地没有实体。所有分类统计见 [category_coverage.csv](category_coverage.csv)，语言、面积密度、重复签名和几何类型见 [regional_coverage.csv](regional_coverage.csv)。
* 多语言/本地语言真实覆盖在缺少标签时为 UNKNOWN，另列显式标签下界；中文比例只是 CJK 字符代理，不等于名称正确性。严格签名重复是重复记录下界，真实地点重复率仍 UNKNOWN。
* 观察到 Overture 地点分类存在明显疑点，例如名称似车站却标为 historic_site，不能把白名单命中数解释成准确户外地点数。低相关类别保留原始属性，不混入户外数量。体育设施类别仍可能包含室内场馆，分类白名单不等于确认适合户外路线关联。

## 相对 OSM 的候选增益

优先匹配上游 OSM 对象 ID，再组合原名/别名、类别及局部米制几何距离。普通实体同名同类 100 米内，山地/聚落等 300 米内为可能匹配；500 米内弱证据或同类 30 米内无同名仅列歧义。多候选不自动合并。OSM 无名但类别已映射的记录也参与匹配，以检查名称增益。名称、类别、几何与层级补充可重叠，不相加为新增地点。

| 研究区 | 来源 | 具名映射候选 | 未匹配候选 | 可能匹配 | 歧义 | 名称/别名补充候选 | 几何补充候选 |
|---|---|---|---|---|---|---|---|
| 深圳市研究框（裁至 OSM 市界） | overture_places | 544 | 325 | 28 | 191 | 0 | 0 |
| 深圳市研究框（裁至 OSM 市界） | overture_base | 2,392 | 0 | 2,391 | 1 | 49 | 0 |
| 深圳市研究框（裁至 OSM 市界） | overture_transportation | 53,206 | 5 | 53,161 | 40 | 827 | 0 |
| 深圳市研究框（裁至 OSM 市界） | geonames | 521 | 280 | 138 | 103 | 122 | 0 |
| 深圳湾公园研究框 | overture_places | 67 | 36 | 1 | 30 | 0 | 0 |
| 深圳湾公园研究框 | overture_base | 74 | 0 | 74 | 0 | 2 | 0 |
| 深圳湾公园研究框 | overture_transportation | 2,625 | 0 | 2,624 | 1 | 35 | 0 |
| 深圳湾公园研究框 | geonames | 20 | 13 | 2 | 5 | 2 | 0 |
| 大沙河绿道研究框 | overture_places | 53 | 33 | 3 | 17 | 0 | 0 |
| 大沙河绿道研究框 | overture_base | 185 | 0 | 185 | 0 | 4 | 0 |
| 大沙河绿道研究框 | overture_transportation | 3,380 | 0 | 3,374 | 6 | 73 | 0 |
| 大沙河绿道研究框 | geonames | 34 | 17 | 7 | 10 | 6 | 0 |
| 梧桐山研究框 | overture_places | 21 | 15 | 1 | 5 | 0 | 0 |
| 梧桐山研究框 | overture_base | 267 | 0 | 267 | 0 | 3 | 0 |
| 梧桐山研究框 | overture_transportation | 2,204 | 2 | 2,197 | 5 | 59 | 0 |
| 梧桐山研究框 | geonames | 22 | 13 | 3 | 6 | 3 | 0 |
| 蒙顶山研究框 | overture_places | 4 | 4 | 0 | 0 | 0 | 0 |
| 蒙顶山研究框 | overture_base | 11 | 0 | 11 | 0 | 0 | 0 |
| 蒙顶山研究框 | overture_transportation | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |
| 蒙顶山研究框 | geonames | 28 | 18 | 3 | 7 | 2 | 0 |
| 川西山区研究框 | overture_places | 79 | 53 | 3 | 23 | 0 | 0 |
| 川西山区研究框 | overture_base | 567 | 0 | 566 | 1 | 67 | 0 |
| 川西山区研究框 | overture_transportation | 1,846 | 2 | 1,841 | 3 | 41 | 0 |
| 川西山区研究框 | geonames | 1,369 | 890 | 317 | 162 | 90 | 0 |
| 阿尔卑斯勃朗峰法国侧研究区 | overture_places | 445 | 284 | 16 | 145 | 0 | 0 |
| 阿尔卑斯勃朗峰法国侧研究区 | overture_base | 673 | 1 | 671 | 1 | 2 | 0 |
| 阿尔卑斯勃朗峰法国侧研究区 | overture_transportation | 2,335 | 0 | 2,334 | 1 | 50 | 0 |
| 阿尔卑斯勃朗峰法国侧研究区 | geonames | 184 | 40 | 93 | 51 | 28 | 0 |
| 赫尔辛基研究框 | overture_places | 3,381 | 1,759 | 452 | 1,170 | 0 | 0 |
| 赫尔辛基研究框 | overture_base | 3,385 | 1 | 3,381 | 3 | 54 | 0 |
| 赫尔辛基研究框 | overture_transportation | 27,993 | 0 | 27,947 | 46 | 461 | 0 |
| 赫尔辛基研究框 | geonames | 809 | 51 | 508 | 250 | 385 | 0 |
| 纽约研究框（裁至纽约州提取范围） | overture_places | 15,705 | 10,432 | 1,175 | 4,098 | 0 | 0 |
| 纽约研究框（裁至纽约州提取范围） | overture_base | 1,361 | 0 | 1,360 | 1 | 10 | 0 |
| 纽约研究框（裁至纽约州提取范围） | overture_transportation | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN | UNKNOWN |
| 纽约研究框（裁至纽约州提取范围） | geonames | 1,518 | 275 | 815 | 428 | 139 | 0 |
| 成都研究框（中心城区及周边，非全市边界） | overture_places | 253 | 151 | 15 | 87 | 0 | 0 |
| 成都研究框（中心城区及周边，非全市边界） | overture_base | 1,826 | 1 | 1,824 | 1 | 13 | 0 |
| 成都研究框（中心城区及周边，非全市边界） | overture_transportation | 60,682 | 16 | 60,536 | 130 | 802 | 0 |
| 成都研究框（中心城区及周边，非全市边界） | geonames | 2,053 | 1,615 | 270 | 168 | 88 | 0 |


代理逐条桌面检查及局限见 [desktop_review.md](desktop_review.md)，正式独立人工样本仍待复核。

详细字段见 [incremental_coverage_vs_osm.csv](incremental_coverage_vs_osm.csv) 和 [candidate_matches.csv](candidate_matches.csv)。名称/别名补充只是集合差候选，可能含重复翻译、噪声或旧名；几何补充只记录从点到线面的候选，不表示边界已获权威认证；层级补充是原字段空值到非空，不代表层级准确率。

## 多来源重叠与独立上游

[upstream_id_fanout.csv](upstream_id_fanout.csv) 列出同一上游记录 ID 关联多个输出 ID 的组，作为重复/版本/多部分语义的审核线索，不能直接认定都是重复真实地点。实际样本中 Huangpu Industrial Zone Station 有两个不同 Overture ID，却共享 Meta record_id 129861367054933，坐标约相差 30 米；同时被标为历史地点，其分类也待核实。原始字段见 evidence/classification_anomaly_samples.json；另对 Children’s Palace Station 进行原始 OSM 周边条目的逐条桌面检查，见 evidence/desktop_station_crosscheck.json。这些代理检查用于暴露误分类和匹配漏检，不代替独立人工真值。

本轮成功获取的 Base 与 Transportation 样本中，按当前白名单筛出的具名候选上游统计均只出现 OpenStreetMap；这支持其在本轮主要是 OSM 分发/重构渠道而不是独立采集补充。该结论只针对本轮已获取主题类型、地区、具名白名单候选，不推广到所有类型或其他国家。

[provenance_summary.csv](provenance_summary.csv) 统计实际记录的 sources.dataset，并保留字段级上游来源；同一记录可以有多个上游，所以数量不可累加。[source_overlap.csv](source_overlap.csv) 比较相同区域、相同规则下的候选重叠，仍不是独立实体级 Jaccard。

[Overture 官方署名](https://docs.overturemaps.org/attribution/)列出 Places 的 Meta、Microsoft、Foursquare、AllThePlaces 等，Base 和 Transportation 包括 OSM。实际抽样还发现 Overture-signals 为 operating_status 字段的处理信号，不能当成另一个独立采集来源；具体 property/resource 见 evidence/overture_processing_signals_sample.json。当前 [Places 说明](https://docs.overturemaps.org/guides/places/)与 OSM 许可的区别不等于各上游彼此没有重复。GeoNames 汇集国家地名来源，GNIS/GNS 也不能再被简单当作完全独立于 GeoNames 的新增库。

Wikidata 已实际解析 16 个与 OSM 户外记录关联的样本，逐条记录语言数、别名、P31、P131、P361、P625 和 GeoNames ID，见 [wikidata_semantic_sample.csv](wikidata_semantic_sample.csv)。该样本对已有链接有选择偏差，不能估计区域地点密度或新增率；它验证的是结构化语义的可获取性。Wikidata 结构化数据为 [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing)，外部链接的几何和图片另行核实授权。

## 实际规模、Schema 和资源

Overture 的数量和文件大小来自实际下载的 STAC collections.parquet，而不是宣传总量。Base 仅验证 land、land_use、water、infrastructure，不包括 bathymetry 和 land_cover；Transportation 为 segment，不把 connector 当户外实体。

| Overture 类型 | 文件数 | 全球来源记录数 | 实际索引压缩 GiB |
|---|---|---|---|
| place | 16 | 90,295,748 | 11.22 |
| land | 64 | 77,516,732 | 28.78 |
| land_use | 32 | 56,848,786 | 17.75 |
| water | 32 | 67,137,224 | 26.98 |
| infrastructure | 16 | 160,422,524 | 13.14 |
| segment | 128 | 354,631,439 | 67.77 |


当前 Places 实际字段为 id、geometry、confidence、names、sources、operating_status、basic_category、taxonomy、version、bbox 及联系地址等；不能用旧 categories 字段假设新版本。Base/Transportation 各类型的实际字段、嵌套结构和类型保存在 reports/evidence/overture_*_schema.txt。GeoNames 为 19 列 TSV，原始字段和完整 featureCodes 已下载。OSM 保留对象类型、版本、标签和由源拓扑组装的几何，未将兴趣点缓冲区当边界。

| GeoNames 国家文件 | 记录数 | 压缩 MiB | 解压 MiB | 无效行/坐标 |
|---|---|---|---|---|
| CH | 82,456 | 2.58 | 10.21 | 0 |
| CN | 962,855 | 30.74 | 126.14 | 0 |
| FI | 552,798 | 13.29 | 65.35 | 0 |
| FR | 175,001 | 6.97 | 24.26 | 0 |
| IT | 124,057 | 4.17 | 15.24 | 0 |
| US | 2,241,490 | 67.82 | 293.03 | 0 |


GeoNames 六国实际共 4,138,657 条来源记录。初始大下载已先核实磁盘和文件体积：工作盘约 387 GB 可用；初始内存受限约 2 GB 可用，因此采用离线流式读取、OSM 磁盘位置索引、GeoParquet 分区与行组裁剪。DuckDB 已安装，但 HTTP 扩展获取失败，实际云端读取使用 PyArrow 缓存 HTTP Range；脚本没有启动付费 Athena/BigQuery 等云计算。

下载清单唯一成功文件累计 2.08 GiB，Overture 分块网络额外日志累计 1.34 GiB。二者不是完全去重的实际账单：重试、协议开销及手工组件下载可能不包含。原始缓存 3.77 GiB，归一化文件 6.09 GiB，地图资产 957.9 MiB。当前文件体积和时间详见 [resource_usage.json](resource_usage.json)。OSM 五份提取文件解析的日志墙钟时间累计 56.3 分钟，Overture 区域/类型查询墙钟时间累计 45.2 分钟（含缓存命中和失败；并发时间不能直接相加为整体耗时）。初轮进程峰值内存及 CPU 秒数未完整采样，为 UNKNOWN，不能用墙钟时间代替 CPU 时间。

全球成本只能给出容量情景：对选定类型设原始压缩规模为 C，保留两版原始数据需约 2C；若假设规范化放大 2–6C、索引 0.5–2C，则总量约 4.5–10C。这是明确假设的规划模型，不是本次全球实测。OSM planet、完整别名表、各国官方资产、全局实体去重及 600 万路线索引成本尚未测量，不能给出可信的全球总价；计算时长、更新 SLA 和金额需在固定硬件、带宽与更新规模下做试跑。

## 27 项来源逐项目录

各项最新可获取版本、全球及区域规模、压缩/解压体积、字段、分类、几何、语言、更新、来源、许可、商用和工程成本全部列入 [data_source_comparison.csv](data_source_comparison.csv)。未获取或无法核实处均显式 UNKNOWN，桌面研究项目没有伪装成下载验证项目。源网页快照及校验和在 data/raw/evidence 与 download_manifest.jsonl；少量证据页面因 TLS/访问问题失败，不能据此补猜许可。

| 来源 | 维护方 | 可获取方式 / 真实几何 | 许可 / 商用状态 | 独立贡献与质量 |
|---|---|---|---|---|
| osm ([官方证据](https://www.openstreetmap.org/copyright)) | OpenStreetMap Foundation / Geofabrik | Regional PBF + replication diffs / Overpass; Point;LineString;Polygon;MultiPolygon | ODbL-1.0; YES_WITH_OBLIGATIONS | Community surveying and imports; upstream varies per feature; Core worldwide named outdoor geometry; density varies |
| overture_places ([官方证据](https://docs.overturemaps.org/guides/places/)) | Overture Maps Foundation | Public AWS/Azure GeoParquet; STAC; bbox row groups; Point | CDLA-Permissive-2.0; Foursquare Apache-2.0; ATP CC0 per record; YES_WITH_OBLIGATIONS | Meta; Microsoft; Foursquare; AllThePlaces and others; not independent of those; Point supplementation; classification errors and stale POIs require review |
| overture_base ([官方证据](https://docs.overturemaps.org/guides/base/)) | Overture Maps Foundation | Public AWS/Azure GeoParquet; STAC; Point;LineString;Polygon;MultiPolygon | ODbL-1.0; YES_WITH_OBLIGATIONS | OSM plus official/other inputs; per-feature sources required; Geometry supplement only when independently sourced or better; no blanket independent gain |
| overture_transportation ([官方证据](https://docs.overturemaps.org/guides/transportation/)) | Overture Maps Foundation | Public GeoParquet segments/connectors; LineString;Point | ODbL-1.0; YES_WITH_OBLIGATIONS | OSM and TomTom; not an independent global trails survey; Named roads/paths; segments are not whole named routes |
| foursquare ([官方证据](https://docs.foursquare.com/data-products/docs/access-fsq-os-places)) | Foursquare | Places Portal account/token; Iceberg; legacy public release prefix empty; Point | Legacy OS Places Apache-2.0; current portal dataset terms UNKNOWN; UNKNOWN_CURRENT_PORTAL | Independent consumer/business collection; overlaps Overture upstream; Cannot validate current regional counts without authorized access token |
| geonames ([官方证据](https://www.geonames.org/export/)) | GeoNames | Daily zipped TSV per country/global; daily modifications/deletes; Point | CC-BY-4.0; YES_WITH_ATTRIBUTION | Aggregates GNIS/GNS and national/community data; potential OSM shared imports; Natural names; settlement/admin codes; no true boundaries |
| wikidata ([官方证据](https://www.wikidata.org/wiki/Wikidata:Database_download)) | Wikimedia Foundation / community | JSON/RDF dumps; SPARQL; entity JSON; Point (P625); external geoshape references are separately licensed | CC0 for structured data; YES_STRUCTURED_DATA | Reference graph and external IDs; possible OSM/Wikipedia/GeoNames common sources; Multilingual labels/aliases, P31/P131/P361, identifiers; not dense footprint source |
| whosonfirst ([官方证据](https://www.whosonfirst.org/download/)) | Who’s On First / Geocode Earth | Country GeoJSON bundles; SQLite; shapefiles; Point;Polygon;MultiPolygon | WOF license plus per-source licenses; CONDITIONAL_PER_SOURCE | Aggregates national/local data, GeoPlanet and others; per-source vintage varies; Hierarchy, concordances and multilingual administrative names; old venues not reliable current POIs |
| alltheplaces ([官方证据](https://alltheplaces.xyz/)) | AllThePlaces community | Website run archives; gzipped GeoJSON/NDJSON according to run; Point | CC0 data; MIT spider code; YES_DATA_LICENSE | Business/organization locator crawls; also upstream of Overture; Mostly branded retail; selected visitor/park operators may help; not global natural geometry |
| gnis ([官方证据](https://www.usgs.gov/us-board-on-geographic-names/download-gnis-data)) | USGS / US Board on Geographic Names | National Map staged ZIP TXT/GDB/GPKG; map service; Point | US government product; release metadata and third-party notes must be retained; CONDITIONAL_METADATA | Official US names; upstream shared with GeoNames; US official/variant natural names; not park footprints |
| gns ([官方证据](https://geonames.nga.mil/geonames/GNSData/)) | US NGA / US Board on Geographic Names | Country/global UTF-8 TSV ZIP; Point | Official foreign geographic names freely available; exact release conditions UNKNOWN; UNKNOWN_PENDING_TERMS | Official foreign names; important GeoNames common upstream; China and remote natural names; no boundaries; cannot count as independent GeoNames gain |
| pad_us ([官方证据](https://www.usgs.gov/programs/gap-analysis-project/science/pad-us-data-download)) | USGS GAP / agencies and landowners | USGS GIS download / state subsets; Polygon;MultiPolygon | Release metadata and source notes UNKNOWN in this run; UNKNOWN_PENDING_RELEASE | Agency/protected-land inventories; overlapping ownership/designation layers; US public open-space/protected boundaries; not every polygon is publicly accessible |
| nls_finland ([官方证据](https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/product-descriptions/topographic-database)) | National Land Survey of Finland | MapSite municipality/custom GPKG; GML/SHP; interfaces may require contract; Point;LineString;Polygon | CC-BY-4.0; YES_WITH_ATTRIBUTION | Official surveys/aerial images/municipal data; may already feed OSM; Strong named nature/paths/water geometries; EPSG:3067 conversion needed |
| swisstopo ([官方证据](https://www.swisstopo.admin.ch/en/landscape-models)) | Swiss Federal Office of Topography | swissNAMES3D / swissTLM3D official downloads/STAC; Point;LineString;Polygon | Swiss OGD conditions; exact asset terms UNKNOWN; UNKNOWN_PENDING_ASSET_TERMS | Official national topography; potential OSM imports; High-quality alpine names and topography; Swiss extent does not cover all Alps |
| ign_france ([官方证据](https://geoservices.ign.fr/bdtopo)) | IGN France | BD TOPO departmental files and Geoportail services; Point;LineString;Polygon | Dataset-specific official license must be verified; UNKNOWN; UNKNOWN_PENDING_OFFICIAL_LICENSE | Official French surveys; shared national data may enter OSM; French alpine terrain and hydrography; no validation completed |
| lantmateriet ([官方证据](https://www.lantmateriet.se/oppnadata)) | Swedish Lantmäteriet | Official open downloads/API; place names product; Point;LineString;Polygon (product dependent) | Open data terms product dependent; exact dataset UNKNOWN; UNKNOWN_PENDING_PRODUCT | Official Swedish geodata; not uniform all-product access; Nordic expansion; validate specific product and access conditions |
| gsi_japan ([官方证据](https://www.gsi.go.jp/LAW/2930-qa.html)) | Geospatial Information Authority of Japan | Fundamental geospatial data / GSI products; Point;LineString;Polygon (product dependent) | GSI content terms plus Survey Act rules; product-specific; CONDITIONAL_PRODUCT_AND_USE | Official mapping; distinguish basemap, names and elevation products; Japan official geometry; commercial and reproduction requirements need product-level review |
| hydrolakes ([官方证据](https://www.hydrosheds.org/products/hydrolakes)) | HydroSHEDS / McGill / WWF and collaborators | Continental/global shapefile downloads; Polygon | CC-BY-4.0 per product page; YES_WITH_ATTRIBUTION | Multi-source lake shorelines; some underlying overlap possible; Global real lake shorelines; not guaranteed named; minimum lake size misses urban ponds |
| hydrorivers ([官方证据](https://www.hydrosheds.org/products/hydrorivers)) | HydroSHEDS / collaborators | Continental/global shapefile downloads; LineString | HydroSHEDS core product license; product page permits commercial use; exact redistribution conditions require technical documentation; YES_CONDITIONAL_PRODUCT_LICENSE | DEM-derived drainage network; independent of OSM mapping but no universal river names; River reach geometry; reaches are not independent named places |
| protected_planet ([官方证据](https://www.protectedplanet.net/en/legal)) | UNEP-WCMC / IUCN | Public downloads / commercial licensed access; Point;Polygon | WDPCA/GD-PAME terms; no commercial use without written permission; NO_WITHOUT_SEPARATE_PERMISSION | Official protected-area reports; overlap with national authorities and OSM; Useful protected boundaries; exclude from freely commercial core |
| natural_earth ([官方证据](https://www.naturalearthdata.com/about/terms-of-use/)) | Natural Earth community | Small-scale SHP/GeoPackage distributions; Point;LineString;Polygon | Public domain; YES | Compiled cartographic dataset; multilingual names include Wikidata; Global context only; too generalized for urban park/trail boundaries |
| shenzhen_open ([官方证据](https://opendata.sz.gov.cn/)) | Shenzhen government data open platform | Dataset catalog / API/download depending on entry; UNKNOWN | UNKNOWN_PER_DATASET; UNKNOWN | Official local government candidate; portal accessibility not a redistribution license; Prioritize park/greenway manager inventories; no bulk commercial permission confirmed |
| china_names ([官方证据](https://dmfw.mca.gov.cn/)) | China Ministry of Civil Affairs national place-name service | Public name lookup; authorized bulk data availability UNKNOWN; UNKNOWN | UNKNOWN; UNKNOWN | Official national names candidate; no authorized bulk open release verified; Do not scrape or treat free website lookup as commercial data permission |
| usfs_trails ([官方证据](https://data.fs.usda.gov/geodata/edw/datasets.php?xmlKeyword=National+Forest+System+Trails)) | USDA Forest Service | National Forest System Trails GDB/SHP and map service; select correct non-MVUM layer; LineString | Asset metadata UNKNOWN; UNKNOWN_PENDING_ASSET_TERMS | Official forest trail inventory; may already contribute to OSM; Genuine trail centerlines; distinguish general trails from motorized-use-only MVUM layers |
| linz_nzgb ([官方证据](https://www.linz.govt.nz/guidance/place-naming/how-use-new-zealand-gazetteer)) | LINZ / New Zealand Geographic Board | CSV and separate LDS point, line and polygon layers; Point;LineString;Polygon | Open Creative Commons; exact layer license UNKNOWN until asset verification; CONDITIONAL_LAYER_ATTRIBUTION | Official name determinations and surveys; possible OSM shared imports; Named real features and Maori variants; geographic coverage New Zealand and associated territories |
| kartverket_ssr ([官方证据](https://kartverket.no/api-og-data/stedsnavndata)) | Norwegian Mapping Authority | Full place-name download and API; GML; Point | CC-BY-4.0 per official government catalog; YES_WITH_ATTRIBUTION | Official central place names register; potential OSM upstream; Names, language variants and administrative membership; not whole-feature boundaries |
| cgn_db ([官方证据](https://natural-resources.canada.ca/maps-tools-publications/tools-applications/canadian-geographical-names-database)) | Natural Resources Canada / Geographical Names Board | Province/territory TXT, Shape, KML; geographical names API; Point | Specific download licence UNKNOWN; UNKNOWN_PENDING_ASSET_TERMS | Official national/provincial names; GeoNames may share upstream; Canadian official natural names; asset-level validation still needed |


## 可用性、授权与后续决策

1. 地点名：OSM、GeoNames、Overture Places 均有实测具名候选；需要逐条确认其准确性及真实地点层级。Wikidata 提供关联样本的语言和语义。
2. 真实区域边界：OSM 和 Base 的源面可直接检查；Places/GeoNames 点不能生成真实边界。官方保护地、NLS、swisstopo、USFS、LINZ 等有独立价值方向，但本轮未验证其区域净增益。
3. 命名线实体：OSM、Transportation 存在实际线几何；运输分段不能直接等同整条绿道或步道。OSM multipolygon 已组装，但非面 route relation 未在本轮拼成完整线路，是明确的低估风险。
4. 中国大陆：只依据裁至深圳的研究区及四川样区候选表讨论，不从“全球覆盖”推断中国密度。深圳开放平台、民政地名服务尚未核实可合法批量商用的数据资产，因此没有爬取或宣称商业增益。
5. 欧美/北欧：本轮以纽约、法国侧勃朗峰、赫尔辛基实际表格为证据；NLS、swisstopo、USFS 等是下一轮定向补充对象，不预设其已实测优于 OSM。
6. 商用：详见 [license_analysis.md](license_analysis.md)。尤其 ODbL、WOF 第三方来源、Foursquare 当前合同及 Protected Planet 商业限制，不得笼统写为“开放可融合”。
7. 核心库与补充库：详见 [recommendation.md](recommendation.md)。本目录是证明数据源价值的研究产物，尚未建设生产融合实体库。

没有使用或上传公司用户轨迹，没有虚构路线关联成功率。后续需合法授权的路线样本、统一地理区域和人工地点标注，才能验证命名、搜索、区域关联及实际路线覆盖。
