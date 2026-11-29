import importlib.util,pathlib,unittest
P=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect/feedparse.py'
class Tests(unittest.TestCase):
 def load(self):
  self.assertTrue(P.exists(),'safe parser not implemented');s=importlib.util.spec_from_file_location('feedparse',P);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
 def test_parse_preserves_release_name_and_hash(self):
  m=self.load();xml=b'<rss><channel><item><title>Show S01E01 2160p DV-AnimeS@ADWeb</title><link>https://feed.example/details.php?id=5</link><enclosure url="https://feed.example/download.php?id=5&amp;key=SECRET" length="123"/><guid>abc</guid></item></channel></rss>';rows=m.parse_rss(xml,'feed.example');self.assertEqual(rows[0]['title'],'Show S01E01 2160p DV-AnimeS@ADWeb');self.assertEqual(rows[0]['size'],123)
 def test_cross_host_and_doctype_are_rejected(self):
  m=self.load()
  for xml in (b'<!DOCTYPE rss><rss/>',b'<rss><channel><item><title>X</title><enclosure url="https://evil.example/d"/></item></channel></rss>'):
   with self.assertRaises(ValueError):m.parse_rss(xml,'feed.example')
 def test_rss_without_channel_is_rejected(self):
  m=self.load()
  for xml in (b'<rss/>',b'<rss><error>token=SECRET</error></rss>'):
   with self.subTest(xml=xml),self.assertRaises(ValueError):m.parse_rss(xml,'feed.example')
 def test_legal_empty_rss_channel_is_valid(self):
  self.assertEqual(self.load().parse_rss(b'<rss version="2.0"><channel/></rss>','feed.example'),[])
 def test_non_xml_rate_limit_200_does_not_succeed(self):
  m=self.load()
  with self.assertRaises(ValueError):m.parse_rss('请至少等待2分钟'.encode(),'feed.example')
if __name__=='__main__':unittest.main()
