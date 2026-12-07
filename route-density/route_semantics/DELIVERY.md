# 路线择优算法：输入、运行与输出

当前交付范围是 Linux/WSL 离线算法包，不是在线 App 服务或完整离线运行时镜像。算法不删除原始轨迹，不修改生产数据。先读本文件，再阅读 INPUT_OUTPUT.md；方案讲解使用《方案介绍.md》。

## 1. 交付内容和环境

包含源码、固定依赖说明、GraphHopper 配置模板、14 条明确标记的合成样例、测试和逐文件 SHA256。真实轨迹、SQLite 数据库、OSM、GraphHopper JAR/图缓存和运行时均不包含。

需要 Python 3.11、NumPy 2.4.6、Pillow 12.2.0、Node.js；C 编译器用于数值加速。现有实验 Node.js 26.1.0；原生 Windows/macOS 未验证。安装依赖需要包源或提前准备的 wheel。

解压后在包根目录执行：

```bash
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.lock.txt
python -m route_semantics.fast_geometry
node --version
```

## 2. 不需要规划器的最小验收

```bash
python -m route_semantics.city_pipeline ingest --source route_semantics/examples/synthetic.ndjson --database work/demo.sqlite3
python -m route_semantics.delivery --database work/demo.sqlite3 --output-dir work/demo-result --region 合成样例
python -m http.server 8768 --bind 127.0.0.1 --directory work/demo-result
```

打开 http://127.0.0.1:8768/final-routes.html 。预期 14 条输入、3 条原始入选、0 条重建，含 1 条空格补充。这个样例验证入库、筛选、补线和输出一致性，不能证明真实道路重建质量。

## 3. 从真实轨迹运行

输入必须先转换成 INPUT_OUTPUT.md 约定的 NDJSON；当前入口不是通用 GPX/GeoJSON 读取器。

```bash
python -m route_semantics.city_pipeline ingest --source data/routes.ndjson --database work/routes.sqlite3
```

自行准备本地 GraphHopper 11.0 foot 服务、覆盖全部路线范围的 OSM 和唯一图版本。graphhopper-city.yml 仅为模板；必须设置 foot、edge_key/osm_way_id 详情，调整路径、图目录及端口。本包不会自动下载、部署或购买外部规划服务。

先运行小批次：

```bash
python -m route_semantics.city_pipeline run --database work/routes.sqlite3 --url http://127.0.0.1:18989 --graph-version '<实际图版本>' --workers 1 --limit 20
python -m route_semantics.city_pipeline status --database work/routes.sqlite3
```

检查后再运行全量和导出：

```bash
python -m route_semantics.city_limited run --database work/routes.sqlite3 --url http://127.0.0.1:18989 --graph-version '<实际图版本>' --workers 2
python -m route_semantics.delivery --database work/routes.sqlite3 --output-dir work/final-result --region 目标区域
```

city_limited 和 city_pipeline 的 run 命令在不指定 limit 的全量运行结束后都会自动归档路线定义，无需另行运行 city_finalize；待处理路线尚未完成时会推迟归档。使用 limit 的小批次运行不自动归档。

需要提高并发时，可将上述全量命令中的 city_limited 改为 city_pipeline，并设置 --workers 16。city_pipeline 支持1～128个worker，不主动设置单核和1 GiB地址空间限制；仍受操作系统或容器资源限制。两个入口使用相同数据库和算法，切换前先停止原任务。

已有一轮产物时不要重新执行上述全量重建。先读 INCREMENTAL.txt：新增 incremental prepare/upgrade 可直接从原结果库和原始文件补出业务编号 routeid 及高程，复用已完成的规划和最终选择。普通delivery也可通过--metadata-cache指定已prepare的缓存，直接导出routeid。需要规划缺失结果时，incremental run 复用独立缓存中的既有关键点，每个窗口只规划、校验一次，不执行删点/补点回退循环，并支持1～128线程及可独立设置的在途数量上限。减少重试可能降低失败路线的恢复率，质量门槛没有放宽。

v4增加incremental batch --regions-list 区域清单.json，按列表顺序自动prepare/upgrade并保存逐区恢复状态。原始NDJSON和已有导出支持gzip输入，不要求先解压；SQLite仍使用未压缩数据库。原始海拔可分级扩范围匹配并有界补短缺口，无需额外高程服务。

规划器自身 CPU/内存需要另行限制。支持批处理续跑；续跑保持源文件路径、大小及修改时间，移动文件可能被识别成新来源。图或算法版本变更先在工作副本验证。

## 4. 已有库时只重新筛选

```bash
python -m route_semantics.delivery --database data/city.sqlite3 --output-dir work/final-result --region 成都 --threshold 10 --low-fraction 0.2 --minimum-meters 500 --overlap-mode compact --overlap-fraction 0.5
```

此入口只读输入数据库，不调用规划器。必须使用独立输出目录；不同策略建议使用不同目录。可复用验证通过的密度缓存，不复用旧选择结论。

| 参数 | 默认值 | 含义 |
|---|---:|---|
| threshold | 10 | 5×5 公里格内不同路线数≤10为低密度，>10为高密度 |
| low-fraction | 0.2 | 低密度长度至少占全程 20% |
| minimum-meters | 500 | 低密度累计长度门槛；不足 500 米短路线要求全长；也是补空格的新增长度门槛 |
| overlap-mode | compact | 高密度重建独有覆盖精简；off 关闭，coverage 为覆盖优先模式 |
| overlap-fraction | 0.5 | compact 独有覆盖比例门槛；coverage 模式建议显式设置 0.1 |
| node | node | Node 可执行文件名或路径 |

固定 5 公里网格，按不超过 20 米步长长度加权积分，超过 1000 米的观测间隙触发原始证据复核。每格不同路线数与人口密度、规划成功率不同。

当前成都执行流程是全量尝试重建后筛选，尚未自动实现“先密度分流、只规划必要路线”。

## 5. 当前接受规则

用户已确认：有完整重建几何的 candidate 和 review 均按可用重建参与筛选、覆盖索引与导出。源库仍保留原状态和质量指标；这是交付接受政策，不是质量分数提升。失败、没有几何及原始证据异常不自动放行。旧严格等价去重默认关闭；覆盖精简是有损展示选择，不证明路线语义等价。

先按全程低密度长度及占比选择整条原始或整条重建，不按网格边界拼线；高密度空格补少量原始覆盖；再对选中重建进行独有覆盖筛选，保护环线、复杂结构及必要区域覆盖。详见 WORKFLOW.md。

## 6. 接收结果

业务核心文件只有 routes.geojson、decisions.csv、report.json。先检查进程退出码为 0 且 run-state.json 为 succeeded，再读取这些文件；旧输出可能在失败后继续存在。

final-routes.html 是最终结果检查页；index.html 是全量证据与密度调参检查页。页面参数调整不会回写正式输出，必须重新执行导出。

coverage.sqlite3、policy*.json、overlap-index.json、selected_routes.ndjson 是内部索引或辅助清单，不要求业务方解析。不能把临时页面简化几何代替正式完整 GeoJSON。

## 7. 验证和边界

```bash
python -m unittest discover -s tests -p 'test_*.py'
node tests/test_density_policy.cjs
node tests/test_final_policy.cjs
node tests/test_overlap_policy.cjs
node tests/test_rebuilt_dedup.cjs
node tests/test_route_motion.cjs
```

完整测试前编译数值内核。核对 CSV 输入行数、入选数、GeoJSON 要素数及报告一致；再用接收方真实小样本复核道路效果。准确率尚无人工标注实验结论。结果不是导航认证。

成都旧演示为 42130→3275（2805 重建+470 原始），不包含此次待审核接受政策。此次未重新计算成都全量，不得把旧结果标为新策略效果。实际版本及验证范围见包外 validation.json。
