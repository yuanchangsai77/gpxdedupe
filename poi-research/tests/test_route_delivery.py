import csv,hashlib,json,unittest
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]

class RouteDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        p=ROOT/'reports/route_label_summary.json'
        if not p.exists():raise unittest.SkipTest('Run tag_routes.py to generate local research artifacts first')
        cls.summary=json.loads(p.read_text())
        if not Path(cls.summary['route_file']).exists() or not (ROOT/'data/normalized/route-labels/relations.jsonl').exists():
            raise unittest.SkipTest('Private local route inputs and generated relationships are not included in Git')
        cls.routes=json.loads(Path(cls.summary['route_file']).read_text())['features']
        cls.records=[json.loads(x) for x in (ROOT/'data/normalized/route-labels/relations.jsonl').read_text().splitlines()]
    def test_every_selected_route_preserved_and_business_ids_match(self):
        actual={r['route_id']:r for r in self.records}
        self.assertEqual(len(actual),len(self.routes))
        for f in self.routes:self.assertEqual(f['properties']['routeid'],actual[f['properties']['route_id']]['routeid'])
    def test_source_file_digest_is_unchanged(self):
        self.assertEqual(hashlib.sha256(Path(self.summary['route_file']).read_bytes()).hexdigest(),self.summary['route_sha256'])
    def test_no_positive_point_relations_or_unsupported_rebuilt_claim(self):
        for r in self.records:
            for m in r['matches']:
                if m['geometry_type'] in ['Point','MultiPoint']:
                    self.assertEqual(m['relation'],'NEARBY_CANDIDATE');self.assertEqual(m['evidence_status'],'PROXIMITY_ONLY')
                if m['evidence_status']=='TRACE_SUPPORTED' and r['geometry_kind']=='rebuilt':
                    self.assertTrue(r['original_evidence_verified']);self.assertIsNotNone(m['original_evidence'])
                self.assertFalse(m['manually_verified'])
    def test_outside_is_unknown_not_no_places(self):
        for r in self.records:
            if r['poi_coverage']=='OUTSIDE':self.assertEqual(r['matches'],[])
        self.assertEqual(self.summary['independent_accuracy'],'UNKNOWN')
    def test_metrics_cannot_exceed_route_length(self):
        for r in self.records:
            for m in r['matches']:
                if 'inside_m' in m:
                    self.assertLessEqual(m['inside_m'],r['length_m']+.1)
                    self.assertLessEqual(m['continuous_m'],m['inside_m']+.1)
                    self.assertGreaterEqual(m['fraction'],0);self.assertLessEqual(m['fraction'],1)
    def test_overview_index_consistent_with_relationships(self):
        text=(ROOT/'visualization/routes_chengdu.js').read_text();features=json.loads(text.split('=',1)[1].rstrip(';'))['features']
        self.assertEqual({f['properties']['route_id'] for f in features},{r['route_id'] for r in self.records})
        rr={r['route_id']:r for r in self.records}
        for f in features:
            supported=[m for m in rr[f['properties']['route_id']]['matches'] if m['evidence_status']=='TRACE_SUPPORTED']
            self.assertEqual(f['properties']['has_main'],any(m['relation']=='MAIN_PLACE' for m in supported))
if __name__=='__main__':unittest.main()
