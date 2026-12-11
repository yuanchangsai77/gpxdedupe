"""Create a source-only, allowlisted algorithm ZIP with per-file checksums."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

VERSION = "route-density-delivery-4.4"
MODULE_FILES = [
    "COVERAGE.md",
    "DEDUP.md",
    "DELIVERY.md",
    "INPUT_OUTPUT.md",
    "REVIEW_ACCEPTANCE.md",
    "DELIVERY_VALIDATION.md",
    "README.md",
    "WORKFLOW.md",
    "OVERLAP.md",
    "__init__.py",
    "adapters.py",
    "build_gallery.py",
    "business_metrics.py",
    "business_routes.py",
    "business_source.py",
    "FINAL_USAGE.txt",
    "BUSINESS_OUTPUT.md",
    "examples/business-fields.example.json",
    "examples/business-route.ndjson",
    "city-route.schema.json",
    "city_finalize.py",
    "city_limited.py",
    "city_pipeline.py",
    "city_rebuild.py",
    "city_road_catalog.py",
    "city_server.py",
    "city_store.py",
    "control_replay.py",
    "city_view.html",
    "comparison.template.html",
    "coverage.py",
    "coverage_fast.py",
    "coverage_rollup.py",
    "coverage_selection.py",
    "coverage_view.html",
    "coverage_view.py",
    "delivery.py",
    "density_batch.py",
    "density_policy.js",
    "final_policy.js",
    "final_view.py",
    "final_view.html",
    "density_refresh.cjs",
    "endpoint_recovery.py",
    "elevation_cache.py",
    "geojson_stream.py",
    "incremental.py",
    "incremental_export.py",
    "incremental_store.py",
    "source_io.py",
    "path_safety.py",
    "ordered_elevation.py",
    "region_batch.py",
    "INCREMENTAL.txt",
    "RELEASE_NOTES.txt",
    "examples/synthetic.ndjson",
    "examples/regions.example.json",
    "failure_diagnosis.py",
    "fast_frechet.c",
    "fast_geometry.py",
    "geometry.py",
    "graphhopper-city.yml",
    "package_delivery.py",
    "overlap_index.py",
    "overlap_policy.js",
    "overlap_report.cjs",
    "rebuilt_dedup.js",
    "rebuilt_dedup.py",
    "requirements.lock.txt",
    "requirements.txt",
    "results/chengdu-density-delivery.json",
    "results/chengdu-road-overlap.json",
    "route_motion.js",
    "sparse_routing.py",
    "方案介绍.md",
]

TESTS = [
    "test_city_pipeline.py",
    "test_city_map.py",
    "test_sparse_routing.py",
    "test_endpoint_recovery.py",
    "test_failure_diagnosis.py",
    "test_coverage.py",
    "test_coverage_selection.py",
    "test_coverage_fast.py",
    "test_coverage_view.py",
    "test_overlap_index.py",
    "test_overlap_policy.cjs",
    "test_rebuilt_dedup.py",
    "test_delivery.py",
    "test_incremental.py",
    "test_incremental_extensions.py",
    "test_review_regressions.py",
    "test_ordered_elevation.py",
    "test_business_metrics.py",
    "test_business_routes.py",
    "test_business_output.py",
    "test_package_delivery.py",
    "test_density_policy.cjs",
    "test_final_policy.cjs",
    "test_rebuilt_dedup.cjs",
    "test_route_motion.cjs",
    "browser_delivery.cjs",
    "browser_coverage.cjs",
    "browser_final.cjs",
]
README = """# 历史路线密度筛选算法包

先读 [最终使用说明](route_semantics/FINAL_USAGE.txt)：复用旧产物、不重新规划或筛选，默认保留原业务时长/均速及其他元数据，计算最终距离、爬升、下降并新增标签。业务主文件是 routes.ndjson，不是 selected_routes.ndjson。

高级流程见 [算法包交付与运行说明](route_semantics/DELIVERY.md)和[输入输出约定](route_semantics/INPUT_OUTPUT.md)。
当前有完整几何的待审核重建按用户确认接受；历史成都3275条结果尚未按此规则重算。
对外讲解使用 [方案介绍](route_semantics/方案介绍.md)。

已有一轮产物：先读 route_semantics/INCREMENTAL.txt。prepare/upgrade复用已有规划和选择，新增原始业务编号routeid及可获得的海拔，不重跑规划器。run可用独立关键点库单次规划，支持1～128线程与独立在途上限；减少重试可能降低失败路线恢复率，质量门槛不变。

v4.2支持batch按区域清单顺序处理和恢复，模板为route_semantics/examples/regions.example.json；原始NDJSON和已有GeoJSON/CSV/NDJSON等输入支持gzip流式读取。原始路线按核验点序继承高程，重绘路线按同分段顺序迁移；默认对仍未补齐的重绘分段启用平滑估计，候选半径逐级最多500米，输出标记elevation_estimates。已有完整XYZ分段不改动；--no-smooth-estimates或区域配置smooth_estimates=false可关闭估计。估计不是新增实测海拔，详见INCREMENTAL.txt。均不需要新的第三方库或外部高程服务。

v4.3新增完整业务路线routes.ndjson，保留原始路线/分段字段并由算法计算距离、爬升、下降、时长、均速。原业务统计键的路径和单位通过--business-fields显式配置，详见route_semantics/BUSINESS_OUTPUT.md；未知字段不猜测覆盖，缺少观测时输出null及原因。旧缓存需重新prepare以补全完整原始记录，然后upgrade复用原有规划和选择。

v4.4仅统一业务输出统计：DistanceCalc Haversine距离（6371009米半径）、AscentCalc默认EMA 0.3与5米阈值，每分段重置。route_metrics记录calculation_policy。已有v4.3完整缓存直接upgrade到新目录，不重跑规划和筛选；时长/均速单位仍不猜测。

包含源码、14条明确标记的密度合成样例、独立完整业务样例、测试和版本清单；不含真实轨迹、数据库、路网图或引擎运行时。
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
"""


def build(output):
    root = Path(__file__).resolve().parent.parent
    output = Path(output)
    if output.suffix != ".zip":
        raise ValueError("delivery output must end in .zip")

    def read_checked(relative):
        path = root / relative
        if path.is_symlink() or not path.resolve().is_relative_to(root):
            raise ValueError("refuse symlinks or out-of-root files in delivery")
        data = path.read_bytes()
        if b"E-SafeNet" in data[:64] or b"\x00" in data[:64]:
            raise ValueError("source file is encrypted or binary: " + relative)
        return data

    payload = {
        "route_semantics/" + name: read_checked("route_semantics/" + name)
        for name in MODULE_FILES
    }
    for name in TESTS:
        payload["tests/" + name] = read_checked("tests/" + name)
    payload["requirements.txt"] = read_checked("route_semantics/requirements.txt")
    payload["requirements.lock.txt"] = read_checked(
        "route_semantics/requirements.lock.txt"
    )
    payload["README.md"] = README.encode()
    payload["VERSION.txt"] = (VERSION + "\n").encode()
    manifest = {
        "version": VERSION,
        "source_only": True,
        "reconstruction_acceptance": "candidate_or_review_with_geometry",
        "release": "2026-12-10-business-routes-2",
        "real_traces_included": False,
        "files": {
            name: {"bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
            for name, data in sorted(payload.items())
        },
    }
    payload["manifest.json"] = json.dumps(
        manifest, ensure_ascii=False, indent=2
    ).encode()
    output.parent.mkdir(parents=True, exist_ok=True)
    temporary = output.with_suffix(".next.zip")
    with zipfile.ZipFile(temporary, "w", zipfile.ZIP_DEFLATED) as archive:
        for name, data in sorted(payload.items()):
            info = zipfile.ZipInfo(name, date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with zipfile.ZipFile(temporary) as archive:
        if archive.testzip():
            raise ValueError("ZIP integrity failure")
    temporary.replace(output)
    checksum = hashlib.sha256(output.read_bytes()).hexdigest()
    output.with_suffix(".zip.sha256").write_text(checksum + "  " + output.name + "\n")
    return {
        "version": VERSION,
        "files": len(payload),
        "bytes": output.stat().st_size,
        "sha256": checksum,
        "output": str(output),
    }


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--output", required=True)
    a = p.parse_args()
    print(json.dumps(build(a.output), ensure_ascii=False))
