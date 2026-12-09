import csv,unittest,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REGION_COUNT=len(json.loads((ROOT/'configs/regions.yaml').read_text())['regions'])
def rows(name):return list(csv.DictReader((ROOT/'reports'/name).open()))
class ReportIntegrity(unittest.TestCase):
 def test_nine_regions_six_sources(self):self.assertEqual(len(rows('regional_coverage.csv')),REGION_COUNT*6)
 def test_overlap_matrix_has_all_pairs(self):
  rr=rows('source_overlap.csv');self.assertEqual(len(rr),REGION_COUNT*15)
  self.assertEqual(len({(r['region'],frozenset([r['source_a'],r['source_b']])) for r in rr}),REGION_COUNT*15)
 def test_same_area_per_region(self):
  rr=rows('regional_coverage.csv')
  for region in {r['region'] for r in rr}:self.assertEqual(len({r['area_km2'] for r in rr if r['region']==region}),1)
 def test_unknown_is_not_zero(self):
  for r in rows('regional_coverage.csv'):
   if r['status']=='UNAVAILABLE':self.assertEqual(r['effective_entities'],'UNKNOWN');self.assertEqual(r['total_records'],'UNKNOWN')
 def test_candidate_partitions(self):
  for r in rows('incremental_coverage_vs_osm.csv'):
   if r['unmatched_candidates']!='UNKNOWN':self.assertEqual(int(r['effective_entities']),sum(int(r[x]) for x in ['unmatched_candidates','probable_matches','ambiguous']))
 def test_no_claimed_confirmed_novelty(self):
  for r in rows('incremental_coverage_vs_osm.csv'):self.assertEqual(r['confirmed_new_places'],'UNKNOWN')
 def test_effective_not_above_records(self):
  for r in rows('regional_coverage.csv'):
   if r['total_records']!='UNKNOWN':self.assertLessEqual(int(r['core_outdoor_entities']),int(r['effective_entities']));self.assertLessEqual(int(r['effective_entities']),int(r['named_records']));self.assertLessEqual(int(r['named_records']),int(r['total_records']))
 def test_research_masks_stay_in_download_extents(self):
  checks=json.loads((ROOT/'reports/evidence/all_region_extract_extent_checks.json').read_text())
  self.assertEqual(len(checks),REGION_COUNT)
  for check in checks:self.assertLessEqual(check['current_mask_outside_km2'],1e-6)
 def test_manifest_is_valid_and_pinned(self):
  for line in (ROOT/'reports/download_manifest.jsonl').read_text().splitlines():
   d=json.loads(line)
   if d['status']=='OK':self.assertEqual(len(d['sha256']),64);self.assertIn('retrieved_at',d)
if __name__=='__main__':unittest.main()
