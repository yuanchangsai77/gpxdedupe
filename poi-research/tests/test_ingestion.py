import unittest,tempfile,importlib.util
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parents[1]
class MissingDataTests(unittest.TestCase):
 def test_missing_country_does_not_become_verified_empty_region(self):
  spec=importlib.util.spec_from_file_location('poi_geonames_test',ROOT/'scripts/parse/geonames.py');module=importlib.util.module_from_spec(spec);spec.loader.exec_module(module)
  with tempfile.TemporaryDirectory() as tmp:
   root=Path(tmp);(root/'reports').mkdir();(root/'reports/download_manifest.jsonl').write_text('')
   with patch.object(module,'ROOT',root),patch.object(module,'REG',[{'id':'helsinki','bbox':[24.8,60.1,25.2,60.35]}]),patch.object(module,'write_entities') as writer:
    module.main();writer.assert_not_called()
if __name__=='__main__':unittest.main()
