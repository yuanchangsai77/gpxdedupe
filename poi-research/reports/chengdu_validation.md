# 成都数据验证

地图默认打开成都研究框（103.5–104.6°E，30.3–31.15°N），覆盖中心城区及部分周边，非完整成都市行政边界。历史九个区域仍可切换。

|来源|状态|原始候选记录|具名核心户外候选|
|---|---|---:|---:|
|osm|VERIFIED|186702|3083|
|overture_places|VERIFIED|4000|253|
|overture_base|VERIFIED|90266|1826|
|overture_transportation|VERIFIED|209531|263|
|foursquare|UNAVAILABLE|UNKNOWN|UNKNOWN|
|geonames|VERIFIED|2308|45|

核心户外候选不含普通具名道路、聚落及行政区，属于规则筛选，未经独立人工核验。同一地点的跨源重复、道路分段和父子地点不能简单相加。全部类别仍可在地图筛选。

Overture 六个类型均已取得，固定版本 2026-11-18.0，于 2026-12-08 补充下载；OSM 复用四川 2026-12-03T23:00:51Z 快照，GeoNames 复用 2026-12-04 中国文件。Foursquare 未取得，覆盖情况 UNKNOWN。地图没有关联真实运动轨迹。

## 复现成都更新

在 poi-research 目录依次运行（下载步骤需要联网；已有缓存会复用）：

```bash
.venv/bin/python scripts/download/overture_ranges.py --region chengdu
.venv/bin/python scripts/parse/osm.py
.venv/bin/python scripts/parse/geonames.py
.venv/bin/python scripts/parse/overture.py --region chengdu
.venv/bin/python scripts/compare/coverage.py --region chengdu
.venv/bin/python scripts/visualize/compact.py
```
