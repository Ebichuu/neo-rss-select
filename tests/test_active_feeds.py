import importlib.util,pathlib,sys,tempfile,unittest
P=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect/core.py';s=importlib.util.spec_from_file_location('active_feed_core',P);core=importlib.util.module_from_spec(s);sys.modules[s.name]=core;s.loader.exec_module(core)
class Tests(unittest.TestCase):
 def test_disabled_feed_pending_never_claims(self):
  with tempfile.TemporaryDirectory() as p:
   store=core.Store(pathlib.Path(p)/'db');store.ingest_batch([core.FeedPoll('one',[]),core.FeedPoll('two',[])],now=0)
   a=core.Candidate('a',1,1,1,True,True,source='CR');b=core.Candidate('b',1,1,1,True,True,source='LINETV')
   store.ingest_batch([core.FeedPoll('one',[a]),core.FeedPoll('two',[b])],now=1)
   self.assertEqual(store.claim_ready(now=2,active_feeds=[]),[])
   self.assertEqual(store.claim_ready(now=2,active_feeds=['two']),[])
   claims=store.claim_ready(now=1801,active_feeds=['two']);self.assertEqual(len(claims),1);self.assertEqual(claims[0].candidate.source,'LINETV')
if __name__=='__main__':unittest.main()
