# 路线择优算法交付清单

直接交出本文件夹即可完成源码和运行方法交付，不要把整个项目或 outputs 目录交出去。

| 文件 | 接收方用途 |
|---|---|
| route-density-algorithm-reviewed.zip | 算法源码、运行说明、输入输出约定、配置模板、合成样例和测试；解压后先读 README.md |
| route-density-algorithm-reviewed.zip.sha256 | 压缩包完整性校验 |
| 方案介绍.md | 页面演示后的整体方案讲解；成都数字标记为旧批次 |
| 输入输出与运行说明.md | 快速确认输入、三个核心输出、环境和运行入口 |
| validation.json | 本次验证范围、结果、包校验值和未覆盖项 |
| README.md | 本清单 |

## 实际使用

首次运行：解压，按 route_semantics/DELIVERY.md 安装依赖、编译内核，然后运行合成样例；预期14条输入、3条原始入选。

完整重建：接收方需自行提供符合格式的 NDJSON、本地 GraphHopper foot 服务和版本化路网。包内不含引擎、OSM、真实成都数据或运行时；支持 Linux/WSL，不是双击即运行的 Windows 应用。

已有库：提供项目格式的 city.sqlite3 即可重新筛选，无需调用规划器。业务只接 routes.geojson、decisions.csv、report.json；退出码0且 run-state.json 为 succeeded 才读取本轮结果。final-routes.html 用于查看最终入选路线。

待审核政策：有完整重建几何的 review 按已确认可用处理；仍需经过最终路线选择，不把失败或无几何当作成功。

## 可选：另行交付成都演示或可复算数据

以下文件不包含在本文件夹，不要默认为算法依赖：

1. 只演示既有效果：outputs/chengdu-city/delivery-v2/final-routes.html。需要密度交互再附同目录 index.html，两页保持同目录；可用 python -m http.server 提供静态访问。底图需网络，路线数据已内嵌。
2. 下游使用既有路线结果：同目录 routes.geojson、decisions.csv、report.json、run-state.json，应成套交付。
3. 接收方复算成都筛选：另交 outputs/chengdu-city/city.sqlite3；先停止写库并制作一致的 SQLite 备份，存在 WAL 时不能只复制主文件。仅完整备份，不删源数据。
4. 接收方重跑成都规划：还需对应 OSM、来源/许可、图版本、引擎配置和 GraphHopper 运行环境；本次未整理为可搬迁的一体部署包，不建议直接复制整个 engine 文件夹宣称可运行。

以上成都页面和结果是旧批次42130→3275，尚未纳入本次待审核接受政策。只能作为历史演示，不能作为新政策的最终验收；新政策结果需要另跑筛选导出。此次没有复制、打包或对外发送真实成都数据；如另交真实数据，应由持有人确认允许共享的范围。

## 不交付

整个仓库、.git、.venv、临时缓存、服务日志、旧v1/v2压缩包、旧验证目录、旧实验结果、受保护的二进制包装源码、个人本机路径配置。不需要将解压后的源码再复制一遍：ZIP已包含。

源码包保留少量高级实验模块用于既有测试和追溯；默认入口、输入和最终结果已明确，不要求接收方使用这些实验功能。
