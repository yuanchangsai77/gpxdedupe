# 历史路线密度筛选算法包

先阅读 [算法包交付与运行说明](route_semantics/DELIVERY.md)和[输入输出约定](route_semantics/INPUT_OUTPUT.md)。
当前有完整几何的待审核重建按用户确认接受；历史成都3275条结果尚未按此规则重算。
对外讲解使用 [方案介绍](route_semantics/方案介绍.md)。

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
