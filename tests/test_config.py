import importlib.util,pathlib,unittest
P=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect/config.py'
class Tests(unittest.TestCase):
 def load(self):
  self.assertTrue(P.exists());s=importlib.util.spec_from_file_location('config',P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 def test_new_feed_validation(self):
  m=self.load();d=m.normalize({'feed_count':2,'feed_0_url':'https://feed.example/rss?k=secret','feed_0_site':2,'feed_0_policy':'auto'});self.assertEqual(len(d['feeds']),1);self.assertEqual(d['wait_donghua'],60);self.assertFalse(d['enabled']);self.assertNotIn('secret',d['feeds'][0]['scope'])
 def test_duplicate_feed_rejected(self):
  m=self.load()
  with self.assertRaises(ValueError):m.normalize({'feed_count':2,**{f'feed_{i}_{k}':v for i in range(2) for k,v in {'url':'https://feed.example/rss','site':2}.items()}})
 def test_private_url_invalid_paths_no_secret_errors(self):
  m=self.load()
  for c in ({'feed_count':1,'feed_0_url':'http://127.0.0.1/rss?key=SECRET','feed_0_site':1},{'path_anime':'relative'}):
   with self.assertRaises(ValueError) as e:m.normalize(c)
   self.assertNotIn('SECRET',str(e.exception))
 def test_minimum_scheduler_interval(self):
  m=self.load()
  with self.assertRaises(ValueError):m.normalize({'cron':'* * * * *'})
  with self.assertRaises(ValueError):m.normalize({'cron':'not-cron'})
if __name__=='__main__':unittest.main()
