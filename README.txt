GPX 两项算法交付

loop-recognition/：路线环结构判断算法、独立运行依赖与合成测试。先读其 README.txt。
route-density/：路线重建、密度分区筛选及重复覆盖精简算法。内容取自原正式 reviewed 交付包，先读其 README.md。

两个目录各自运行，环线算法保持不变；密度算法新增可选增量升级入口，字段约定见运行说明。密度包原有的少量高级实验和展示文件属于正式交付白名单，按原包保留，避免破坏依赖与验收。

已移出：旧裁切方案、旧版本算法压缩包、重复历史实验结果、完整真实成都数据库、引擎缓存、服务日志及旧运行产物。

展示材料已按确认恢复到 demos/：环线识别、重绘样本、密度筛选、最终结果，以及内部诊断。运行 python demos/serve.py 后打开 http://127.0.0.1:8766/。仅恢复必要的内嵌成都展示数据，旧批次已标识；底图需要网络。
成都历史结果不是本次新规则的验收数据。重建真实路线仍需自行提供输入、本地 GraphHopper 和版本化路网。

cleanup-manifest.json 记录来源、文件校验、备份路径及验证范围。临时备份可能随系统清理失效；需要长期保存时请另行迁移。

2026-12-07 增量升级：deliveries/route-density-incremental-v4.2.zip 为可转交源码包；先读 deliveries/使用说明.txt。复用已有阶段2和最终结果，只补业务routeid与可取得的高程，不重跑全量规划。

v4增加区域清单顺序处理、gzip输入以及有界扩大范围和短缺口插值；模板位于route-density/route_semantics/examples/regions.example.json。

v4.1已完成缺陷审查与独立包验证，详细变更见route-density/route_semantics/RELEASE_NOTES.txt。

v4.2修正原始高程点序继承与重绘顺序迁移，已有缓存保持兼容，v4.1历史包保留。

2026-12-09 地理实体调研与路线地点关系：poi-research/ 为独立调研目录，包含十研究区开放数据覆盖、许可分析和成都最终入选路线的三类地点关系验证。先读 poi-research/README.md；现有本地地图入口为 poi-research/visualization/index.html。原始数据、真实轨迹、逐路线业务编号明细和大型地图分块不提交，首次检出需按说明用授权本地数据生成。
