# 历史路线密度筛选算法包

先阅读 [算法包交付与运行说明](route_semantics/DELIVERY.md)和[输入输出约定](route_semantics/INPUT_OUTPUT.md)。
当前有完整几何的待审核重建按用户确认接受；历史成都3275条结果尚未按此规则重算。
对外讲解使用 [方案介绍](route_semantics/方案介绍.md)。

已有一轮产物：先读 route_semantics/INCREMENTAL.txt。prepare/upgrade复用已有规划和选择，新增原始业务编号routeid及可获得的海拔，不重跑规划器。run可用独立关键点库单次规划，支持1～128线程与独立在途上限；减少重试可能降低失败路线恢复率，质量门槛不变。

v4.2支持batch按区域清单顺序处理和恢复，模板为route_semantics/examples/regions.example.json；原始NDJSON和已有GeoJSON/CSV/NDJSON等输入支持gzip流式读取。原始路线按核验点序继承高程，重绘路线按同分段顺序迁移；默认对仍未补齐的重绘分段启用平滑估计，候选半径逐级最多500米，输出标记elevation_estimates。已有完整XYZ分段不改动；--no-smooth-estimates或区域配置smooth_estimates=false可关闭估计。估计不是新增实测海拔，详见INCREMENTAL.txt。均不需要新的第三方库或外部高程服务。

包含源码、14条明确标记的合成样例、测试和版本清单；不含真实轨迹、数据库、路网图或引擎运行时。
运行环境为Linux/WSL，详细依赖及新重建的GraphHopper准备条件见运行说明。

快速验证：

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock.txt
python -m route_semantics.city_pipeline ingest --source route_semantics/examples/synthetic.ndjson --database work/demo.sqlite3
python -m route_semantics.delivery --database work/demo.sqlite3 --output-dir work/demo-result --region 合成样例
```

预期14条输入、3条原始入选（含1条空格补充），不涉及真实道路重建验证。
输出清单、CSV、完整GeoJSON、报告及HTML均在work/demo-result。
manifest.json记录算法版本、文件列表和SHA256；不同数据与路网可能产生不同结果。
