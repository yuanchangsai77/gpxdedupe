# 统一地理实体结构建议（未部署）

采用“来源记录 → 候选实体链接 → 字段事实”三层结构，保留每个原始来源的独立性。本阶段没有改变现有 App、Cloud、Agent 请求或响应契约。

## 来源记录

| 字段 | 类型与语义 |
|---|---|
| entity_id | 内部来源记录键；当前为 source:source_entity_id，不表示跨库真实地点 ID |
| source / source_entity_id | 数据集标识与原始稳定 ID，OSM 必须保留 node/way/relation 类型 |
| name / names / aliases | 原始主名、按 BCP 47 语言编码的名称、别名数组；无法确定别名语言则保持 UNKNOWN |
| category / categories / subcategory | 首要映射类、一对多映射类、原始细类；映射版本必填；主类不用于覆盖其他映射 |
| original_category | 当前验证文件保存完整原始属性，正式结构拆出原始类别和 raw_properties |
| geometry / geometry_type | EPSG:4326 GeoJSON 或 WKB；只能是源数据真实几何；不能把缓冲区当边界 |
| geometry_accuracy | 空间精度与角色：surveyed_boundary、approximate_point、label_point、centerline、UNKNOWN；本轮未核实精度统一 SOURCE_UNSPECIFIED |
| centroid | 几何计算质心；非独立采集坐标，当前使用经纬度平面计算，仅作展示；凹面质心可能在面外，不作为出入口、距离或归属依据；正式库另记录计算 CRS 与方法 |
| country_code / administrative_hierarchy | 国家码和有序行政层级引用；不要将地址字符串强行认定为权威层级 |
| parent_entity_ids | 层级关系候选；需关系类型、来源和有效期；行政隶属不等于空间包含 |
| confidence / importance | 原始可信度和重要程度；不同来源数值不可直接比较；缺失 null |
| source_version / source_license | 固定下载版本与许可证，禁止仅记录 latest 链接 |
| source_provenance | property / provider / resource / dataset / record_id / license / version；保留全链上游 |
| updated_at / retrieved_at | 原始记录更新时间与实际获取时间，缺失更新时间 null；二者不可互相代替 |

## 字段事实（建议另表）

```json
{
  "canonical_entity_id": "internal-only-id",
  "field_path": "/names/zh",
  "value": "原始名称",
  "source": "dataset-id",
  "source_entity_id": "original-id",
  "source_version": "pinned-release",
  "source_license": "license-identifier-or-UNKNOWN",
  "source_provenance": [],
  "retrieved_at": "ISO-8601 UTC",
  "valid_from": null,
  "valid_to": null,
  "transform": "identity",
  "review_status": "UNREVIEWED"
}
```

字段值分别跟踪名称、别名、分类、坐标、边界、层级。若公园名称来自 GeoNames，边界来自 OSM，仍分别保留 CC-BY 与 ODbL 来源，不将实体整体标成 CC0。匹配结果另表保存双方记录 ID、规则版本、候选距离、几何关系、名称证据、类别证据、人工判定和不确定性；关系允许 one-to-many 和 disputed，不对近邻记录自动合并。

真实地点、子地点、入口、观景点、步道分段与整条步道是不同层级。道路分段数、面碎片数、同一公园点面数不能直接作为独立地点数。正式实体去重与全局命名均属于下一阶段。
