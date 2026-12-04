环线判断算法独立交付

Python 3.10+。在本目录执行：
python -m pip install -r requirements.txt
python gpx_dedupe_project/loop_recognition.py input.gpx --out report.json

验证：
python -m unittest discover -s gpx_dedupe_project/tests -p "test_*.py" -v

核心算法与原项目逐字节一致。保留原包路径以兼容已有 Python 导入；不依赖旧网页、裁切或路线方案模块。测试中的旧流程隔离检查改为使用测试替身，避免引入已移除的旧模块。

结果区分整体闭合、简单环、闭合行程和无法确定。只读输入，不裁切路线；预算不足时应检查 partial 诊断。
真实道路准确率未在此次整理中重新评估。
