import ast,importlib.util,pathlib,unittest,sys,types
P=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect/identity.py'
class Tests(unittest.TestCase):
 def load(self):
  self.assertTrue(P.exists());s=importlib.util.spec_from_file_location('identity',P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 def test_invalid_linetv_season_is_not_converted(self):
  m=self.load();self.assertFalse(m.valid_episode([{'season_number':1,'episode_number':34}],3,10));self.assertTrue(m.valid_episode([{'season_number':1,'episode_number':34}],1,34))
 def test_name_boundaries_and_whole_season_held(self):
  m=self.load();self.assertEqual(m.single_episode([1],[34]),(1,34));self.assertIsNone(m.single_episode([1],[]));self.assertIsNone(m.single_episode([1],[1,2]))
 def test_empty_metadata_is_not_valid(self):
  m=self.load();self.assertFalse(m.valid_episode([],1,1));self.assertFalse(m.valid_episode(None,1,1))
if __name__=='__main__':unittest.main()
