from pathlib import Path
import json,csv,datetime,collections,hashlib
ROOT=Path(__file__).resolve().parents[1];OUT=ROOT/'reports'
def csvrows(name):
 p=OUT/name;return list(csv.DictReader(p.open())) if p.exists() else []
def table(headers,rows):return '| '+' | '.join(headers)+' |\n|'+'|'.join(['---']*len(headers))+'|\n'+''.join('| '+' | '.join(str(x).replace('|',' / ').replace('\n',' ') for x in row)+' |\n' for row in rows)
def number(x):
 try:return f'{int(x):,}'
 except:return x or 'UNKNOWN'
def main():
 cov=csvrows('regional_coverage.csv');inc=csvrows('incremental_coverage_vs_osm.csv');sources=csvrows('data_source_comparison.csv');provenance=csvrows('provenance_summary.csv');wikidata=csvrows('wikidata_semantic_sample.csv')
 regs=json.loads((ROOT/'configs/regions.yaml').read_text())['regions'];names={r['id']:r['name'] for r in regs};by={(r['region'],r['source']):r for r in cov};date=datetime.datetime.now(datetime.timezone.utc).isoformat()
 inv=json.loads((OUT/'overture_global_inventory.json').read_text());gn=json.loads((OUT/'geonames_inventory.json').read_text());manifest=[json.loads(l) for l in (OUT/'download_manifest.jsonl').read_text().splitlines()]
 unique={r['key']:r for r in manifest if r.get('status')=='OK'}
 queries=[json.loads(l) for l in (OUT/'overture_queries.jsonl').read_text().splitlines()];last={(x['region'],x['type']):x for x in queries}
 status=collections.Counter(x['status'] for x in last.values());network=sum(x.get('network_bytes',0) for x in queries)
 resource={'generated_at':date,'source_snapshot_date':'2026-12-04 initial acquisition; Chengdu Overture acquired 2026-12-08 at same pinned release; OSM data timestamp 2026-12-03T23:00:51Z; Overture 2026-11-18.0','manifest_successful_unique_files':len(unique),'manifest_downloaded_bytes_unique':sum(x.get('bytes',0) for x in unique.values()),'overture_range_network_bytes_logged':network,'overture_regional_query_status':dict(status),'overture_global_selected_types':inv,'geonames_downloaded_country_records':sum(x['records'] for x in gn['countries']),'geonames_country_compressed_bytes':sum(x['compressed_bytes'] for x in gn['countries']),'geonames_country_uncompressed_bytes':sum(x['uncompressed_bytes'] for x in gn['countries']),'memory_peak':'UNKNOWN_NOT_INSTRUMENTED_FOR_INITIAL_RUNS','cpu_seconds':'UNKNOWN_NOT_INSTRUMENTED','paid_cloud_compute_calls':0}
 osm_logs=OUT/'osm_parse.jsonl'
 osm_runs=[json.loads(x) for x in osm_logs.read_text().splitlines()] if osm_logs.exists() else []
 resource['osm_parse_wall_seconds_sum']=round(sum(x.get('elapsed_seconds',0) for x in osm_runs),2)
 resource['overture_query_wall_seconds_sum']=round(sum(x.get('elapsed_seconds',0) for x in queries),2)
 resource['overlapping_region_source_record_note']='regional records overlap and are not independent entities'
 for sub in ['data/raw','data/normalized','visualization']:
  resource[sub+'_bytes']=sum(p.stat().st_size for p in (ROOT/sub).rglob('*') if p.is_file())
 (OUT/'resource_usage.json').write_text(json.dumps(resource,indent=2))
 rows=[]
 for r in regs:
  row=[r['name']]
  for src in ['osm','overture_places','overture_base','overture_transportation','geonames']:
   rr=by.get((r['id'],src),{});row.append(number(rr.get('core_outdoor_entities','UNKNOWN'))+(' *' if rr.get('status')=='PARTIAL_TYPES' else ''))
  rows.append(row)
 coverage_table=table(['研究区','OSM','Overture Places','Overture Base','Overture Transportation','GeoNames'],rows)
 increment_table=table(['研究区','来源','具名映射候选','未匹配候选','可能匹配','歧义','名称/别名补充候选','几何补充候选'],[[names.get(r['region'],r['region']),r['source'],number(r.get('effective_entities')),number(r.get('unmatched_candidates')),number(r.get('probable_matches')),number(r.get('ambiguous')),number(r.get('name_or_alias_gain_candidates')),number(r.get('geometry_gain_candidates'))] for r in inc if r['source']!='foursquare'])
 global_table=table(['Overture 类型','文件数','全球来源记录数','实际索引压缩 GiB'],[[x['type'],x['files'],number(x['records']),f"{x['compressed_bytes']/2**30:.2f}"] for x in inv])
 country_table=table(['GeoNames 国家文件','记录数','压缩 MiB','解压 MiB','无效行/坐标'],[[x['country'],number(x['records']),f"{x['compressed_bytes']/2**20:.2f}",f"{x['uncompressed_bytes']/2**20:.2f}",x['invalid_rows_or_coordinates']] for x in gn['countries']])
 available_table=table(['来源','维护方','可获取方式 / 真实几何','许可 / 商用状态','独立贡献与质量'],[[r['source']+' ([官方证据]('+r['official_evidence'].split('|')[0].strip()+'))',r['maintainer'],r['access']+'; '+r['geometry_types'],r['license']+'; '+r['commercial_use'],r['provenance']+'; '+r['quality_and_business_value']] for r in sources])
 confirmed='**当前不能给出经独立人工核验的“OSM 不存在的新增真实地点”总数，该指标为 UNKNOWN。** 所有未匹配计数均为待核验候选；候选数不是真实地点数，不是召回率，也不是可直接入库数量。'
 text=f'''# 开放地理实体与 POI 数据源调研及覆盖验证

生成时间：{date}。数据获取主要发生于 2026-12-04；成都 Overture 样本于 2026-12-08 补充获取，沿用同一固定发布版本，OSM / GeoNames 复用已有快照。之后的本地处理不意味着数据已自动刷新。OSM 数据时刻为 2026-12-03T23:00:51Z；Overture 为 2026-11-18.0，schema 2.0.0；GeoNames 为 2026-12-04 国家文件。结论只对这些实际快照及研究区成立，不称为发布当日最新数据。

## 结论与证据等级

已完成 27 个数据源/产品的官方证据目录、OSM 五个区域 PBF 与 {len(regs)} 个研究区的解析、GeoNames 六国完整国家文件解析、Overture 三个主题内六个相关类型的实际区域读取，以及 16 个 OSM 链接的 Wikidata 实体样本。Overture 共 {len(last)} 个区域/类型任务，成功 {status['OK']}，失败 {status['FAILED']}。失败原因见 overture_queries.jsonl，不以零记录代替失败。Foursquare 当前官方访问方式需要 Portal 访问令牌；公开旧 S3 release/ 前缀实际 KeyCount=0。因此其独立区域覆盖、与 Overture 的精确重复率及当前完整产品授权为 UNKNOWN。

OSM 适合做真实线面与户外基线，GeoNames 是地名候选补充，Overture Places 是点位候选补充；Overture Base/Transportation 不应因来自另一个发布渠道就被当作独立采集库。尚无证据证明某个来源在全球“有效独立户外地点”上全面优于 OSM。下表可以回答规则筛选后的候选丰富度，不能绕过质量与来源审核。

{confirmed}

## 测试范围和可比性

所有来源使用 configs/regions.yaml 中同一研究几何和 WGS84 椭球面积。深圳及三个子框裁至 OSM 市界，排除香港；这是深圳部分研究区，不是全市普查。勃朗峰统一裁至实际法国提取范围，纽约亦裁至纽约州提取范围，避免跨境或跨州下载缺口造成假增益。蒙顶山和川西等无可信景区边界时保留明确研究框。研究框不是真实公园、绿道或山体边界；重叠区域不可求和。完整定义、匹配阈值和误差风险见 [methodology.md](methodology.md)。

## 实际核心户外候选丰富度

以下为 core_outdoor_entities：要求具名、几何有效、命中分类白名单，排除 OTHER、行政区、聚落和命名道路。完整 effective_entities 仍保留后三者供区域命名与道路检索。道路段数、点面副本和不同来源记录均未当作已去重真实地点。

{coverage_table}

* 表中 UNKNOWN 表示缺失数据或失败，不表示当地没有实体。所有分类统计见 [category_coverage.csv](category_coverage.csv)，语言、面积密度、重复签名和几何类型见 [regional_coverage.csv](regional_coverage.csv)。
* 多语言/本地语言真实覆盖在缺少标签时为 UNKNOWN，另列显式标签下界；中文比例只是 CJK 字符代理，不等于名称正确性。严格签名重复是重复记录下界，真实地点重复率仍 UNKNOWN。
* 观察到 Overture 地点分类存在明显疑点，例如名称似车站却标为 historic_site，不能把白名单命中数解释成准确户外地点数。低相关类别保留原始属性，不混入户外数量。体育设施类别仍可能包含室内场馆，分类白名单不等于确认适合户外路线关联。

## 相对 OSM 的候选增益

优先匹配上游 OSM 对象 ID，再组合原名/别名、类别及局部米制几何距离。普通实体同名同类 100 米内，山地/聚落等 300 米内为可能匹配；500 米内弱证据或同类 30 米内无同名仅列歧义。多候选不自动合并。OSM 无名但类别已映射的记录也参与匹配，以检查名称增益。名称、类别、几何与层级补充可重叠，不相加为新增地点。

{increment_table}

代理逐条桌面检查及局限见 [desktop_review.md](desktop_review.md)，正式独立人工样本仍待复核。

详细字段见 [incremental_coverage_vs_osm.csv](incremental_coverage_vs_osm.csv) 和 [candidate_matches.csv](candidate_matches.csv)。名称/别名补充只是集合差候选，可能含重复翻译、噪声或旧名；几何补充只记录从点到线面的候选，不表示边界已获权威认证；层级补充是原字段空值到非空，不代表层级准确率。

## 多来源重叠与独立上游

[upstream_id_fanout.csv](upstream_id_fanout.csv) 列出同一上游记录 ID 关联多个输出 ID 的组，作为重复/版本/多部分语义的审核线索，不能直接认定都是重复真实地点。实际样本中 Huangpu Industrial Zone Station 有两个不同 Overture ID，却共享 Meta record_id 129861367054933，坐标约相差 30 米；同时被标为历史地点，其分类也待核实。原始字段见 evidence/classification_anomaly_samples.json；另对 Children’s Palace Station 进行原始 OSM 周边条目的逐条桌面检查，见 evidence/desktop_station_crosscheck.json。这些代理检查用于暴露误分类和匹配漏检，不代替独立人工真值。

本轮成功获取的 Base 与 Transportation 样本中，按当前白名单筛出的具名候选上游统计均只出现 OpenStreetMap；这支持其在本轮主要是 OSM 分发/重构渠道而不是独立采集补充。该结论只针对本轮已获取主题类型、地区、具名白名单候选，不推广到所有类型或其他国家。

[provenance_summary.csv](provenance_summary.csv) 统计实际记录的 sources.dataset，并保留字段级上游来源；同一记录可以有多个上游，所以数量不可累加。[source_overlap.csv](source_overlap.csv) 比较相同区域、相同规则下的候选重叠，仍不是独立实体级 Jaccard。

[Overture 官方署名](https://docs.overturemaps.org/attribution/)列出 Places 的 Meta、Microsoft、Foursquare、AllThePlaces 等，Base 和 Transportation 包括 OSM。实际抽样还发现 Overture-signals 为 operating_status 字段的处理信号，不能当成另一个独立采集来源；具体 property/resource 见 evidence/overture_processing_signals_sample.json。当前 [Places 说明](https://docs.overturemaps.org/guides/places/)与 OSM 许可的区别不等于各上游彼此没有重复。GeoNames 汇集国家地名来源，GNIS/GNS 也不能再被简单当作完全独立于 GeoNames 的新增库。

Wikidata 已实际解析 {len(wikidata)} 个与 OSM 户外记录关联的样本，逐条记录语言数、别名、P31、P131、P361、P625 和 GeoNames ID，见 [wikidata_semantic_sample.csv](wikidata_semantic_sample.csv)。该样本对已有链接有选择偏差，不能估计区域地点密度或新增率；它验证的是结构化语义的可获取性。Wikidata 结构化数据为 [CC0](https://www.wikidata.org/wiki/Wikidata:Licensing)，外部链接的几何和图片另行核实授权。

## 实际规模、Schema 和资源

Overture 的数量和文件大小来自实际下载的 STAC collections.parquet，而不是宣传总量。Base 仅验证 land、land_use、water、infrastructure，不包括 bathymetry 和 land_cover；Transportation 为 segment，不把 connector 当户外实体。

{global_table}

当前 Places 实际字段为 id、geometry、confidence、names、sources、operating_status、basic_category、taxonomy、version、bbox 及联系地址等；不能用旧 categories 字段假设新版本。Base/Transportation 各类型的实际字段、嵌套结构和类型保存在 reports/evidence/overture_*_schema.txt。GeoNames 为 19 列 TSV，原始字段和完整 featureCodes 已下载。OSM 保留对象类型、版本、标签和由源拓扑组装的几何，未将兴趣点缓冲区当边界。

{country_table}

GeoNames 六国实际共 {resource['geonames_downloaded_country_records']:,} 条来源记录。初始大下载已先核实磁盘和文件体积：工作盘约 387 GB 可用；初始内存受限约 2 GB 可用，因此采用离线流式读取、OSM 磁盘位置索引、GeoParquet 分区与行组裁剪。DuckDB 已安装，但 HTTP 扩展获取失败，实际云端读取使用 PyArrow 缓存 HTTP Range；脚本没有启动付费 Athena/BigQuery 等云计算。

下载清单唯一成功文件累计 {resource['manifest_downloaded_bytes_unique']/2**30:.2f} GiB，Overture 分块网络额外日志累计 {network/2**30:.2f} GiB。二者不是完全去重的实际账单：重试、协议开销及手工组件下载可能不包含。原始缓存 {resource['data/raw_bytes']/2**30:.2f} GiB，归一化文件 {resource['data/normalized_bytes']/2**30:.2f} GiB，地图资产 {resource['visualization_bytes']/2**20:.1f} MiB。当前文件体积和时间详见 [resource_usage.json](resource_usage.json)。OSM 五份提取文件解析的日志墙钟时间累计 {resource['osm_parse_wall_seconds_sum']/60:.1f} 分钟，Overture 区域/类型查询墙钟时间累计 {resource['overture_query_wall_seconds_sum']/60:.1f} 分钟（含缓存命中和失败；并发时间不能直接相加为整体耗时）。初轮进程峰值内存及 CPU 秒数未完整采样，为 UNKNOWN，不能用墙钟时间代替 CPU 时间。

全球成本只能给出容量情景：对选定类型设原始压缩规模为 C，保留两版原始数据需约 2C；若假设规范化放大 2–6C、索引 0.5–2C，则总量约 4.5–10C。这是明确假设的规划模型，不是本次全球实测。OSM planet、完整别名表、各国官方资产、全局实体去重及 600 万路线索引成本尚未测量，不能给出可信的全球总价；计算时长、更新 SLA 和金额需在固定硬件、带宽与更新规模下做试跑。

## 27 项来源逐项目录

各项最新可获取版本、全球及区域规模、压缩/解压体积、字段、分类、几何、语言、更新、来源、许可、商用和工程成本全部列入 [data_source_comparison.csv](data_source_comparison.csv)。未获取或无法核实处均显式 UNKNOWN，桌面研究项目没有伪装成下载验证项目。源网页快照及校验和在 data/raw/evidence 与 download_manifest.jsonl；少量证据页面因 TLS/访问问题失败，不能据此补猜许可。

{available_table}

## 可用性、授权与后续决策

1. 地点名：OSM、GeoNames、Overture Places 均有实测具名候选；需要逐条确认其准确性及真实地点层级。Wikidata 提供关联样本的语言和语义。
2. 真实区域边界：OSM 和 Base 的源面可直接检查；Places/GeoNames 点不能生成真实边界。官方保护地、NLS、swisstopo、USFS、LINZ 等有独立价值方向，但本轮未验证其区域净增益。
3. 命名线实体：OSM、Transportation 存在实际线几何；运输分段不能直接等同整条绿道或步道。OSM multipolygon 已组装，但非面 route relation 未在本轮拼成完整线路，是明确的低估风险。
4. 中国大陆：只依据裁至深圳的研究区及四川样区候选表讨论，不从“全球覆盖”推断中国密度。深圳开放平台、民政地名服务尚未核实可合法批量商用的数据资产，因此没有爬取或宣称商业增益。
5. 欧美/北欧：本轮以纽约、法国侧勃朗峰、赫尔辛基实际表格为证据；NLS、swisstopo、USFS 等是下一轮定向补充对象，不预设其已实测优于 OSM。
6. 商用：详见 [license_analysis.md](license_analysis.md)。尤其 ODbL、WOF 第三方来源、Foursquare 当前合同及 Protected Planet 商业限制，不得笼统写为“开放可融合”。
7. 核心库与补充库：详见 [recommendation.md](recommendation.md)。本目录是证明数据源价值的研究产物，尚未建设生产融合实体库。

没有使用或上传公司用户轨迹，没有虚构路线关联成功率。后续需合法授权的路线样本、统一地理区域和人工地点标注，才能验证命名、搜索、区域关联及实际路线覆盖。
'''
 (OUT/'data_source_research.md').write_text(text)
 recommendation=f'''# 数据源选型建议

依据：2026-12-04 实际下载快照，后续本地统计；范围及限制见 methodology.md。**目前没有证明某一开放源在全球独立有效户外实体上全面优于 OSM。**

## 推荐接入次序

| 角色 | 来源 | 选择原因与上线门槛 |
|---|---|---|
| 核心基线 | OSM / Geofabrik | 本轮各研究区有实际线面与名称；统一保留 ODbL 来源、对象粒度和版本，不把分段数量当地点数 |
| 地名补充 | GeoNames | 六国文件已验证；优先自然地名、偏远地名和行政代码。点位精度、名称别名及与 GNIS/GNS/OSM 的重叠需继续复核 |
| 点位补充候选 | Overture Places | 实际区域候选已测；必须排除低相关 POI、校验错误分类和失效地点，按上游追踪 Foursquare/ATP 等共同来源 |
| 有条件的工程分发 | Overture Base / Transportation | 已验证真实几何和版本化获取；优先检查来源与字段补充价值，不能替代独立新增证明；Transportation 两处超时为 UNKNOWN |
| 语义补充 | Wikidata | 16 个关联样本验证多语言、别名、类型与行政关系可获取；适合沿现有 ID 增补，非密集 POI 或真实边界主库 |
| 下一轮区域专项 | 芬兰 NLS、swisstopo、USFS trails、PAD-US、LINZ、挪威 SSR、GNIS/GNS | 有官方独立采集方向；应对实际资产许可、几何范围和同框净增益逐项验证后接入，不从官方身份推导全部开放 |
| 层级专项 | Who’s On First | 若行政层级与多语地名缺口明确，再验证 country bundle 的数据年代、来源许可和实际边界 |
| 暂缓重复建设 | Foursquare 独立全量、AllThePlaces 全量 | Foursquare 当前访问需要令牌且产品条款待查；ATP 偏商业连锁、已可能由 Overture 引入。只为可证明的独立字段或户外类别增益接入 |
| 不纳入无需额外授权商用核心 | Protected Planet | 商用需要书面许可，不能以免费查看/下载替代授权 |
| 只作概览 | Natural Earth | 小比例尺，不能用作真实运动地点精确边界 |

## 同区实测：核心户外候选

{coverage_table}

这些数值是规则筛选后的来源记录，不是人工确认的独立地点。完整有效候选还包含道路、聚落和行政类；候选新增、名称/几何等信息增益见 incremental_coverage_vs_osm.csv。{confirmed}

## 十个核心问题的回答

1. **哪些比 OSM 更丰富？** 表内可直接比较各区规则候选数；不能从中得出经核验的全球真实地点优劣。公园、山峰和步道应分别比较，不能用餐饮总量证明优势。
2. **中国大陆增益？** 深圳四区采用统一市界裁剪，成都、蒙顶山及川西样区使用各自统一研究框实测；仅能报告增量候选与信息补充候选。独立新增真实地点数量 UNKNOWN。政府门户尚未验证可批量商用的独立数据资产。
3. **欧美和北欧优势？** 纽约、法国侧阿尔卑斯和赫尔辛基见表；区域官方库有明确的地名、地形或步道方向，但其净增益需下一轮实际下载证明。
4. **点状补充？** Overture Places 与 GeoNames 已验证，Wikidata 验证语义关联样本；Foursquare 独立数据未获当前访问。
5. **边界和线性补充？** OSM、Base 与 Transportation 已实际解析；其他官方库和 Hydro 系列可专项验证。缓冲区、GeoNames 点、Places 点都不能用来冒充真实边界。
6. **重复和共同上游多少？** source_overlap.csv 是候选重叠，provenance_summary.csv 是实测上游出现次数。Foursquare 独立全量不可获取，其精确重复率 UNKNOWN；多上游记录不能累计为独立地点。
7. **各源独立信息增益多少？** incremental_coverage_vs_osm.csv 已逐区域分开候选新增、名称/类别/几何/层级增益；没有独立人工复核的确认新增总数 UNKNOWN，不能把未匹配数直接当答案。
8. **哪些可以合法商用？** OSM/相应 Overture 主题、GeoNames、结构化 Wikidata、ATP 等有明确许可路径，但各有适用条款；具体来源隔离与许可义务见 license_analysis.md。Foursquare 当前 Portal、部分官方资产仍待明确；Protected Planet 不可无额外许可商用。
9. **全球资源成本？** 本轮实际资源见 resource_usage.json；Overture 选定类型全球压缩规模来自真实 STAC 索引。全球去重、索引和路线关联成本未做全量试跑，金额和 CPU 预算 UNKNOWN，报告只提供有标注假设的容量模型。
10. **最终选择？** 以 OSM 为几何和户外基线；GeoNames、Overture Places、Wikidata 分别按地名、点位、语义补充。Base/Transportation 优先按已证明的工程与字段收益采用；官方区域数据做下一轮定向试验，不急于多库全量融合。

## 下一轮最小决策实验

优先从本轮未匹配候选与歧义队列中按地区/类别/上游分层做独立人工核查，并统计精确率及置信区间；分别报告公园点面副本、整条步道与道路段、旧快照差异。随后仅下载一个芬兰官方区域、一个美国森林步道/保护地子区和一份明确许可的中国本地清单，对同一研究几何重复本流程。达到有业务意义且授权清晰的净增益再扩大接入。

未使用路线样本，路线命名、搜索或地点关联成功率 UNKNOWN。下一阶段需合法授权的匿名路线与人工地点真值；本研究不修改生产业务逻辑。
'''
 (OUT/'recommendation.md').write_text(recommendation)
 # Evidence table contains hashes without copying copyrighted source prose.
 evidence=table(['缓存键','原始官方地址','获取时间 UTC','结果','SHA-256 / 失败原因'],[[r['key'],r['url'],r.get('retrieved_at','UNKNOWN'),r['status'],r.get('sha256',r.get('error','UNKNOWN'))] for r in manifest])
 (OUT/'evidence_index.md').write_text('# 原始证据索引\n\n原文保存在 data/raw；同一官方页面在不同日期可能发生变化。文件校验用于固定本次证据，不代表内容准确性的保证。\n\n'+evidence)
 print(json.dumps({'reports_written':4,'sources':len(sources),'coverage_rows':len(cov),'resource':resource},ensure_ascii=False),flush=True)
if __name__=='__main__':main()
