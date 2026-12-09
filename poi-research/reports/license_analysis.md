# 数据许可、商业使用与融合分析

证据核查日期：2026-12-04。这里只给出有证据的工程分层建议；未下载或未核实的具体资产授权为 UNKNOWN。许可证状态以下载版本及原始声明为准，不以项目代码仓库的 LICENSE 替代数据许可。

| 数据 | 商用与主要义务 | 本阶段处置 |
|---|---|---|
| OSM / Geofabrik | [ODbL 1.0](https://www.openstreetmap.org/copyright)允许商业使用，要求署名；公开使用衍生数据库时可能触发相应数据库提供及同许可义务，具体取决于使用结构 | 原始库、归一化来源记录、比较成果分别保留；不自动生成统一商业融合库 |
| Overture Base / Transportation | [官方 attribution](https://docs.overturemaps.org/attribution/)为这些主题标明 ODbL；不能因为下载自 Overture 就按 Places 的许可使用 | 与 OSM 同级追踪数据库义务；记录 sources.property / dataset / record_id / license |
| Overture Places | [官方说明](https://docs.overturemaps.org/guides/places/)指出无 OSM 数据；具体上游存在 CDLA-Permissive-2.0、Apache-2.0、CC0 等不同条款 | 可作为商用候选，但保留上游许可及 NOTICE；不是“所有记录都只有 CDLA” |
| Foursquare | 旧 OS Places 公开数据的 Apache-2.0 与当前 Portal 可获取产品及合同不能混同；[当前访问页](https://docs.foursquare.com/data-products/docs/access-fsq-os-places)要求账号令牌 | 当前产品条款、最新可下载版本 UNKNOWN；未获取令牌，不注册账号或接受合同。Overture 内 Foursquare 记录沿其来源声明分析 |
| GeoNames | [官方导出说明](https://www.geonames.org/export/)及下载 readme 声明 CC-BY；当前说明为 CC-BY-4.0，需署名及许可链接并标记修改 | 与 OSM 进行候选匹配时保持来源；不得把原始近似点解释为边界 |
| Wikidata | [结构化数据 CC0](https://www.wikidata.org/wiki/Wikidata:Licensing)；条目链接的 Commons 图像、外部地图形状和网页正文不自动属于 CC0 | 只抽取结构化事实与来源，外部几何单独核实 |
| Who’s On First | [官方许可页](https://www.whosonfirst.org/docs/licenses/)要求链接许可，含不同第三方原始数据授权和年代 | 必须逐来源核实，不笼统写为完全 CC0；实际导入前审核具体 country bundle |
| AllThePlaces | [官方仓库](https://github.com/alltheplaces/alltheplaces/blob/master/README.md)区分 CC0 数据与 MIT 爬虫代码 | 可作补充候选；数据许可声明不免除可能存在的第三方权益或质量核查；本次不自行爬商业地图 |
| 芬兰 NLS | [具体 Topographic Database 页面](https://www.maanmittauslaitos.fi/en/maps-and-spatial-data/datasets-and-interfaces/product-descriptions/topographic-database)标 CC-BY-4.0，需记录机构、数据集及交付时间 | 优先区域补充；开放数据不意味着所有 API 服务均免费或免合同 |
| HydroLAKES | [HydroLAKES](https://www.hydrosheds.org/products/hydrolakes)页面明确为 CC-BY-4.0 | 许可须随实际资产一起归档；名称和几何独立追踪 |
| HydroRIVERS | [实际产品页](https://www.hydrosheds.org/products/hydrorivers)允许科学、教育和商业用途，但指向 HydroSHEDS 核心产品技术文档中的许可，不能写成 HydroLAKES 的 CC-BY-4.0 | 商用有官方依据；再分发、署名等具体条款待技术文档与资产一并核实 |
| Protected Planet WDPCA / GD-PAME | [现行条款](https://www.protectedplanet.net/en/legal)规定商业用途需 UNEP-WCMC 事先书面许可；API 也不向商业用途开放 | 不纳入无需额外许可的商用核心；不因可免费查看或下载而认定可商用 |
| Natural Earth | [官方 terms](https://www.naturalearthdata.com/about/terms-of-use/)为 public domain | 可作全球概览；比例尺不足以支持真实公园边界判断 |
| GNIS / GNS、PAD-US、swisstopo、IGN、瑞典、日本、深圳及中国地名服务 | 官方数据并不自动意味着每一资产均无条件商用；本轮未获取的具体许可及再分发条件详见对比表 UNKNOWN | 优先查明具体资产、版本和第三方来源再导入；不从门户访问权限推导批量数据授权 |

## 来源隔离与字段级溯源

本目录的规范化文件仍然一源一文件；研究地图是在本地同时展示不同来源，不进行字段覆盖写入。候选匹配表只给出来源记录之间的可审核联系，不能据此宣称已完成许可兼容的生产级融合。物理分库本身不自动免除 ODbL，仍需依据实际公开产品、数据库组织和数据抽取方式判断。

后续统一实体每个字段值必须带：source、source_entity_id、source_version、source_license、source_provenance、retrieved_at、transform，以及继承的 NOTICE/attribution。允许一个字段有多个候选值，禁止只保留“最佳值”后删除原来源。实体链接和原始字段需可拆分、可重建、可按授权停止使用。

## 研究范围本身的来源

深圳四区研究掩膜由 OSM 市界与研究框相交得到，配置保留 ODbL 派生来源；不把这个范围作为另一个可无条件再授权的市界库。勃朗峰和纽约的 Geofabrik 提取范围用于本次同框研究，其提取范围文件的具体再分发授权未单独验证，记录为 UNKNOWN，不建议当作商业地理边界产品再发布。其他矩形只是研究配置，不是权威地点边界。
