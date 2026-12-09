import sys,unittest
from pathlib import Path
from shapely.geometry import LineString,MultiLineString,Point,box
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts/compare'))
from route_relations import Trace,classify,evidence_status,measure

class RouteRelations(unittest.TestCase):
    def relations(self,g,place,cats=('PARK',)):
        return {x['relation']:x for x in classify(Trace(g),place,cats)}
    def test_park_is_main_and_endpoints_inside(self):
        rr=self.relations(LineString([(10,20),(990,20)]),box(0,0,1000,100))
        self.assertIn('MAIN_PLACE',rr);self.assertIn('START_PLACE',rr);self.assertIn('END_PLACE',rr)
    def test_near_park_is_not_inside(self):
        self.assertEqual(self.relations(LineString([(10,-1),(990,-1)]),box(0,0,1000,100)),{})
    def test_boundary_riding_is_not_activity_inside(self):
        self.assertEqual(self.relations(LineString([(10,0),(990,0)]),box(0,0,1000,100)),{})
    def test_brief_crossing_is_passage_not_main(self):
        rr=self.relations(LineString([(-500,50),(1500,50)]),box(0,0,100,100))
        self.assertIn('PASS_THROUGH',rr);self.assertNotIn('MAIN_PLACE',rr)
    def test_near_point_never_proves_passage(self):
        rr=self.relations(LineString([(0,0),(1000,0)]),Point(500,1),('PEAK',))
        self.assertEqual(set(rr),{'NEARBY_CANDIDATE'})
    def test_transverse_line_crossing_not_along_greenway(self):
        rr=self.relations(LineString([(0,-500),(0,500)]),LineString([(-500,0),(500,0)]),('GREENWAY',))
        self.assertEqual(rr,{})
    def test_aligned_greenway(self):
        rr=self.relations(LineString([(0,5),(1000,5)]),LineString([(0,0),(1000,0)]),('GREENWAY',))
        self.assertIn('MAIN_PLACE',rr)
    def test_internal_part_end_not_route_endpoint(self):
        rr=self.relations(MultiLineString([[(-500,10),(50,10)],[(60,10),(1500,10)]]),box(0,0,100,100))
        self.assertNotIn('START_PLACE',rr);self.assertNotIn('END_PLACE',rr)
    def test_fragments_do_not_accumulate_into_continuous_run(self):
        trace=Trace(MultiLineString([[(0,10),(100,10)],[(200,10),(300,10)]]))
        self.assertEqual(measure(trace,box(-10,0,500,20))['continuous_m'],100)
    def test_large_original_gap_cannot_prove_crossing(self):
        rr=classify(Trace(LineString([(-1000,10),(1000,10)]),original=True),box(0,0,100,20),['PARK'])
        self.assertEqual(rr,[])
    def test_rebuilt_without_original_support_is_not_confirmed(self):
        self.assertEqual(evidence_status('PASS_THROUGH',{},True,True),'REBUILT_ONLY')
        self.assertEqual(evidence_status('PASS_THROUGH',{'PASS_THROUGH'},True,True),'TRACE_SUPPORTED')
    def test_hole_is_not_park(self):
        area=box(0,0,1000,1000).difference(box(100,100,900,900))
        self.assertEqual(self.relations(LineString([(200,500),(800,500)]),area),{})
if __name__=='__main__':unittest.main()
