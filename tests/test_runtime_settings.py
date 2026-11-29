import importlib.util,pathlib,tempfile,unittest,sys
P=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect/core.py'
spec=importlib.util.spec_from_file_location('settings_core',P);core=importlib.util.module_from_spec(spec);sys.modules[spec.name]=core;spec.loader.exec_module(core)
class Tests(unittest.TestCase):
 def test_configured_wait_and_source_order_consumed(self):
  with tempfile.TemporaryDirectory() as d:
   store=core.Store(pathlib.Path(d)/'state.db',wait_anime=2700,wait_donghua=7200,wait_series=900,source_order=('LINETV','CR','Baha'))
   store.ingest_batch([core.FeedPoll('f',[])],now=0)
   c=core.Candidate('one',1,1,1,True,True,kind='anime',source='CR')
   store.ingest_batch([core.FeedPoll('f',[c])],now=1)
   self.assertEqual(store.claim_ready(now=1801),[])
   preferred=core.Candidate('two',1,1,1,True,True,kind='anime',source='LINETV')
   store.ingest_batch([core.FeedPoll('f',[preferred])],now=1900)
   self.assertEqual(store.claim_ready(now=1900)[0].candidate.source,'LINETV')
 def test_seen_ids_are_queryable_without_private_payload(self):
  with tempfile.TemporaryDirectory() as d:
   store=core.Store(pathlib.Path(d)/'state.db')
   self.assertFalse(store.is_initialized('f'))
   store.ingest_batch([core.FeedPoll('f',[core.Candidate('old',None,None,None)])],now=0)
   self.assertTrue(store.is_initialized('f'));self.assertEqual(store.fresh_ids('f',['old','new']),{'new'})
if __name__=='__main__':unittest.main()
