import unittest,sys
from pathlib import Path
S=Path(__file__).resolve().parents[1]/'scripts';sys.path[:0]=[str(S/'normalize'),str(S/'compare')]
from common import *
from coverage import matcher,effective
class SemanticsTests(unittest.TestCase):
 def e(self,name='Park',xy=(114,22.5),cats=['PARK']):return entity('x','1',name,{},[],cats,{'type':'Point','coordinates':xy},{},'v','UNKNOWN')
 def test_same_name_far_is_not_duplicate(self):
  reg={'bbox':[113,22,115,23]};self.assertFalse(matcher([self.e()],reg)(self.e(xy=(114.02,22.5))))
 def test_same_coordinate_different_name_is_ambiguous(self):
  self.assertEqual(matcher([self.e()],{'bbox':[113,22,115,23]})(self.e(name='Other'))[0][1],'AMBIGUOUS')
 def test_name_and_category_and_distance(self):
  self.assertEqual(matcher([self.e()],{'bbox':[113,22,115,23]})(self.e(xy=(114.0001,22.5)))[0][1],'PROBABLE_MATCH')
 def test_no_buffer_as_geometry(self):self.assertEqual(self.e()['geometry_type'],'Point')
 def test_retail_excluded(self):self.assertEqual(ov_categories({'basic_category':'restaurant','taxonomy':{'hierarchy':['food_and_drink']}},'place','X'),['OTHER'])
 def test_new_overture_taxonomy(self):self.assertIn('PARK',ov_categories({'basic_category':'park','taxonomy':{'primary':'national_park'}},'place','X'))
 def test_names_required(self):self.assertFalse(effective(self.e(name='')))
 def test_closed_excluded(self):
  e=self.e();e['original_category']['operating_status']='permanently_closed';self.assertFalse(effective(e))
 def test_stable_osm_upstream_identity(self):
  b=self.e(name='Old');b['entity_id']='osm:node/123'
  e=self.e(name='New');e['source_provenance']=[{'dataset':'OpenStreetMap','record_id':'n123@4'}]
  self.assertEqual(matcher([b],{'bbox':[113,22,115,23]})(e)[0][1],'PROBABLE_MATCH')
 def test_one_to_many(self):self.assertEqual(osm_categories({'boundary':'national_park','leisure':'nature_reserve'}),['NATURE_RESERVE','PARK'])
 def test_non_lake_water_not_lake(self):self.assertNotIn('LAKE',osm_categories({'natural':'water','water':'river'}))
if __name__=='__main__':unittest.main()
