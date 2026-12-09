import unittest
from route_semantics.ordered_elevation import aligned_parts, OrderedElevation


class OrderedElevationTests(unittest.TestCase):
    def test_original_duplicate_positions_keep_each_observation_height(self):
        observed = [[[104, 30, 100], [104.001, 30, 110], [104, 30, 180]]]
        source = [[[p[0], p[1]] for p in observed[0]]]
        aligned = aligned_parts(source, {"parts": observed})
        self.assertEqual([p[2] for p in aligned[0]], [100, 110, 180])

    def test_cache_alignment_never_accepts_reordered_points_or_missing_height(self):
        source = [[[104, 30], [104.001, 30]]]
        self.assertIsNone(aligned_parts(source, {"parts": [[[104.001, 30, 1], [104, 30, 2]]]}))
        self.assertIsNone(aligned_parts(source, {"parts": [[[104, 30, 1], None]]}))

    def test_retraced_positions_follow_first_then_second_visit(self):
        source = [[104,30,100], [104.001,30,110], [104.001,30.001,120], [104.001,30,180], [104,30,190]]
        output = [[p[0], p[1]+.00001] for p in source]
        result = OrderedElevation(source, 80).transfer(output)
        self.assertIsNotNone(result)
        self.assertAlmostEqual(result[1][0], 110, delta=1)
        self.assertAlmostEqual(result[3][0], 180, delta=1)
        self.assertLess(result[1][0], result[3][0])

    def test_no_height_extrapolation_for_distant_endpoint(self):
        source = [[104,30,100],[104.001,30,110]]
        self.assertIsNone(OrderedElevation(source, 20).transfer([[104,30],[104.01,30]]))

    def test_original_parts_are_not_pooled_at_identical_coordinates(self):
        source = [[[104,30],[104.001,30]], [[104,30],[104.001,30]]]
        observed = {"parts": [[[104,30,100],[104.001,30,110]], [[104,30,200],[104.001,30,210]]]}
        parts = aligned_parts(source, observed)
        for part, expected in zip(parts, (100,200)):
            result = OrderedElevation(part, 20).transfer(source[0])
            self.assertEqual(result[0][0], expected)

    def test_competing_histories_that_merge_later_remain_ambiguous(self):
        source = [[104,30,90],[104.0002,30,100],[104.0002,30.0002,110],[104.0002,30,200],[104.0004,30,210]]
        output = [[104,30],[104.0002,30],[104.0004,30]]
        result = OrderedElevation(source, 20).transfer(output)
        self.assertEqual(result[1], (None, "conflict"))

    def test_export_restores_original_height_order_even_from_existing_xyz(self):
        import json
        from pathlib import Path
        import tempfile
        from route_semantics.city_pipeline import ingest
        from route_semantics.delivery import export_geometries
        from route_semantics.incremental_store import prepare
        from route_semantics.incremental_export import upgrade
        from route_semantics.geojson_stream import features
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            raw = root / "raw.ndjson"
            points = [[104,30,100],[104.001,30,110],[104,30,180]]
            raw.write_text(json.dumps({"topRouteId":"repeat","segments":[{"routePoints":[
                {"longitude":p[0],"latitude":p[1],"altitude":p[2]} for p in points
            ]}]})+'\n')
            db, cache = root/'routes.sqlite3', root/'cache.sqlite3'
            ingest(raw, db)
            old = root/'old';old.mkdir()
            export_geometries(db,[{"id":1,"keep":True,"kind":"original","reason":"test"}],old/'routes.geojson')
            feature = next(features(old/'routes.geojson'))
            feature['geometry']['coordinates']=[[[p[0],p[1],140] for p in points]]
            (old/'routes.geojson').write_text(json.dumps({'type':'FeatureCollection','features':[feature]}))
            (old/'report.json').write_text('{"total":1,"exported_routes":1}')
            (old/'run-state.json').write_text('{"state":"succeeded"}')
            prepare(db,cache)
            report = upgrade(db,cache,old,root/'new')
            result = next(features(root/'new/routes.geojson'))
            self.assertEqual(result['geometry']['coordinates'][0],points)
            self.assertEqual(report['original_direct_points'],3)

    def test_large_part_falls_back_before_allocating_alignment_layers(self):
        sampler = OrderedElevation([[104,30,100],[104.001,30,110]],20)
        self.assertIsNone(sampler.transfer([[104,30]]*10001))

    def test_smooth_estimate_resolves_crossing_and_is_slope_bounded(self):
        from route_semantics.ordered_elevation import smooth_transfer
        from route_semantics.geometry import distance
        source = [[104,30,90],[104.0002,30,100],[104.0002,30.0002,110],
                  [104.0002,30,200],[104.0004,30,210]]
        output = [[104,30],[104.0002,30],[104.0004,30]]
        heights, details = smooth_transfer(source, output)
        self.assertEqual(len(heights), len(output))
        self.assertEqual(details['estimated_points'], 3)
        self.assertGreater(details['maximum_adjustment_m'], 0)
        for i in range(1, len(output)):
            self.assertLessEqual(abs(heights[i]-heights[i-1]),
                                 .3*distance(output[i],output[i-1])+1e-8)

    def test_smooth_estimate_expands_radius_but_rejects_remote_points(self):
        from route_semantics.ordered_elevation import smooth_transfer
        source = [[104,30,100],[104.001,30,105],[104.002,30,110]]
        output = [[104,30],[104.001,30.002],[104.002,30]]
        heights, detail = smooth_transfer(source, output)
        self.assertEqual(detail['match_radius_m'], 300)
        self.assertEqual(len(heights),3)
        self.assertIsNone(smooth_transfer(source, [[104,30],[105,31],[104.002,30]]))

    def test_smooth_estimate_tolerates_local_backtracking(self):
        from route_semantics.ordered_elevation import smooth_transfer
        source = [[104,30,100],[104.001,30,102],[104.002,30,104],[104.003,30,106]]
        output = [[104,30],[104.002,30],[104.001,30],[104.003,30]]
        self.assertIsNone(OrderedElevation(source,20).transfer(output))
        heights, _ = smooth_transfer(source, output)
        self.assertEqual(len(heights), len(output))

    def test_smooth_profile_removes_spike_and_handles_duplicate_xy(self):
        from route_semantics.ordered_elevation import smooth_profile
        from route_semantics.geometry import distance
        points = [[104+i*.0001,30] for i in range(5)]
        heights = smooth_profile(points, [100,100,500,100,100])
        self.assertEqual(heights, [100]*5)
        points = [[104,30],[104,30],[104.001,30]]
        heights = smooth_profile(points, [100,200,110])
        self.assertEqual(heights[0], heights[1])
        for i in range(1,len(points)):
            self.assertLessEqual(abs(heights[i]-heights[i-1]),
                                 .3*distance(points[i],points[i-1])+1e-8)

    def test_spatial_fallback_does_not_borrow_from_another_verified_part(self):
        import json
        import sqlite3
        import tempfile
        from pathlib import Path
        from route_semantics.city_pipeline import ingest
        from route_semantics.city_store import pack
        from route_semantics.delivery import export_geometries
        from route_semantics.incremental_store import prepare
        from route_semantics.incremental_export import upgrade
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            original = [[[104,30,100],[104.002,30,110]],
                        [[104,30.005,200],[104.002,30.005,210]]]
            raw = root/'raw.ndjson'
            raw.write_text(json.dumps({'topRouteId': 'parts', 'segments': [
                {'routePoints': [{'longitude': p[0], 'latitude': p[1], 'altitude': p[2]}
                                 for p in part]} for part in original
            ]})+'\n')
            database, cache = root/'routes.db', root/'cache.db'
            ingest(raw, database)
            rebuilt = [[[104,30],[104.001,30.005],[104.002,30]],
                       [[p[0],p[1]] for p in original[1]]]
            with sqlite3.connect(database) as db:
                db.execute("UPDATE routes SET rebuilt=?,state='candidate' WHERE id=1", (pack(rebuilt),))
            old = root/'old'
            old.mkdir()
            export_geometries(database, [{'id':1,'keep':True,'kind':'rebuilt','reason':'test'}], old/'routes.geojson')
            (old/'report.json').write_text('{"total":1,"exported_routes":1}')
            (old/'run-state.json').write_text('{"state":"succeeded"}')
            prepare(database, cache)
            report = upgrade(database, cache, old, root/'new', smooth_estimates=False)
            self.assertEqual(report['xy_routes'], 1)
            self.assertGreater(report['missing_points'], 0)

    def test_sparse_diagonal_uses_line_sized_index(self):
        sampler = OrderedElevation([[104,30,100], [105,31,200]], 20)
        self.assertLess(len(sampler.grid), 5000)
        self.assertTrue(sampler.candidates([104.5,30.5]))
        reverse = OrderedElevation([[105,31,200], [104,30,100]], 20)
        self.assertLess(len(reverse.grid), 5000)
        self.assertTrue(reverse.candidates([104.5,30.5]))

    def test_smooth_estimate_respects_alignment_budget(self):
        from route_semantics.ordered_elevation import smooth_transfer
        self.assertIsNone(smooth_transfer([[104,30,100],[104.001,30,110]], [[104,30]]*10001))
