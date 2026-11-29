import importlib.util,json,pathlib,sys,tempfile,types,unittest
ROOT=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect'
pkg=types.ModuleType('runtime_test_plugin');pkg.__path__=[str(ROOT)];sys.modules[pkg.__name__]=pkg
class Tests(unittest.TestCase):
 def runtime(self):
  p=ROOT/'runtime.py';self.assertTrue(p.exists());spec=importlib.util.spec_from_file_location('runtime_test_plugin.runtime',p);m=importlib.util.module_from_spec(spec);sys.modules[spec.name]=m;spec.loader.exec_module(m);return m
 def backend(self):
  class Backend:
   def __init__(self):self.items={};self.sent=[];self.existing=False;self.raise_submit=False
   def fetch(self,f):return self.items.get(f['id'],[])
   def recognize(self,item,feed):return {'tmdbid':1,'season':1,'episode':1,'episode_valid':True,'source':item['source'],'category':'anime','resolution':1080,'neo_priority':1,'title':item['title'],'payload':{'title':'作品','season':1,'episode':1,'site':feed.get('site','测试站'),'feed':{'name':feed.get('name','')},'item':item}}
   def exists(self,p):return self.existing
   def submit(self,p):
    if self.raise_submit:raise TimeoutError('secret URL')
    self.sent.append(p);return 'a'*40
  return Backend()
 def test_baseline_then_two_feeds_choose_cr_once(self):
  m=self.runtime();b=self.backend();feeds=[{'id':'f1','enabled':True,'name':'一'},{'id':'f2','enabled':True,'name':'二'}]
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,{'wait_anime':30,'wait_donghua':60,'wait_series':60,'source_order':'CR > LINETV > Baha','feeds':feeds},b);r.run(now=0)
   b.items={'f1':[{'id':'1','title':'Show S01E01 1080p LINETV WEB-DL AAC-G','source':'LINETV'}],'f2':[{'id':'2','title':'Show S01E01 1080p CR WEB-DL AAC-G','source':'CR'}]};s=r.run(now=1)
   self.assertEqual(len(b.sent),1);self.assertEqual(b.sent[0]['item']['source'],'CR');self.assertEqual(s['totals']['downloads'],1);r.run(now=2);self.assertEqual(len(b.sent),1)
 def test_submission_display_uses_claimed_winner_not_last_candidate(self):
  m=self.runtime();b=self.backend()
  feeds=[{'id':'winner','enabled':True,'name':'获选RSS','site':'获选站'},{'id':'last','enabled':True,'name':'末尾RSS','site':'末尾站'}]
  with tempfile.TemporaryDirectory() as p:
   config={'feeds':feeds};r=m.Runtime(p,config,b);r.run(now=0)
   b.items={'winner':[{'id':'cr','title':'Show S01E01 CR','source':'CR'}],'last':[{'id':'lt','title':'Show S01E01 LINETV','source':'LINETV'}]}
   s=r.run(now=1);selected=s['downloads'][0]
   self.assertEqual(selected['feed'],'获选RSS');self.assertEqual(selected['site'],'获选站')
   self.assertEqual(selected['episode'],'S01E01');self.assertEqual(selected['resource_name'],'Show S01E01 CR')
   history=m.Runtime(p,config,b).snapshot(now=2)['history'][0]
   self.assertEqual(history['feed'],'获选RSS');self.assertEqual(history['site'],'获选站')
   b.items['last']=[{'id':'later','title':'Show S01E01 LINETV later','source':'LINETV'}]
   history=r.run(now=3)['history'][0]
   self.assertEqual(history['feed'],'获选RSS');self.assertEqual(history['site'],'获选站')
   self.assertEqual(len(b.sent),1)
 def test_bad_rss_response_never_establishes_baseline(self):
  m=self.runtime();parser=importlib.import_module('runtime_test_plugin.feedparse')
  for bad in (b'<rss/>',b'<rss><error>token=SECRET</error></rss>'):
   with self.subTest(bad=bad),tempfile.TemporaryDirectory() as p:
    b=self.backend();response=[bad];feeds=[{'id':'f','enabled':True,'name':'一'}]
    b.fetch=lambda feed:[dict(item,source='CR') for item in parser.parse_rss(response[0],'feed.example')]
    r=m.Runtime(p,{'feeds':feeds},b);s=r.run(now=0)
    self.assertFalse(r.store.is_initialized('f'));self.assertEqual(b.sent,[]);self.assertNotIn('SECRET',str(s))
    item=b'<item><title>Show S01E01 CR</title><guid>old</guid><enclosure url="https://feed.example/old"/></item>'
    response[0]=b'<rss><channel>'+item+b'</channel></rss>';r.run(now=1)
    self.assertTrue(r.store.is_initialized('f'));self.assertEqual(b.sent,[])
    response[0]=b'<rss><channel>'+item+item.replace(b'old',b'new')+b'</channel></rss>';r.run(now=2)
    self.assertEqual(len(b.sent),1)
 def test_inventory_positive_does_not_count_download(self):
  m=self.runtime();b=self.backend();b.existing=True;feeds=[{'id':'f','enabled':True,'name':'一'}]
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,{'feeds':feeds},b);r.run(now=0);b.items={'f':[{'id':'new','title':'X CR','source':'CR'}]};s=r.run(now=1);self.assertEqual(b.sent,[]);self.assertEqual(s['totals']['downloads'],0)
 def test_lost_display_recovers_without_releasing_submitted_or_unknown(self):
  m=self.runtime();feeds=[{'id':'f','enabled':True,'name':'一'}]
  for state in ('submitted','unknown'):
   for damaged in (None,'{broken token=SECRET','[]','{"records":[],"downloads":{},"issues":null}','{"records":{},"downloads":[],"issues":[]}','drop_downloads'):
    if state=='unknown' and damaged=='drop_downloads':continue
    with self.subTest(state=state,damaged=damaged),tempfile.TemporaryDirectory() as p:
     b=self.backend();b.raise_submit=state=='unknown';config={'feeds':feeds}
     r=m.Runtime(p,config,b);r.run(now=0);b.items={'f':[{'id':'first','title':'Show S01E01 CR','source':'CR'}]};r.run(now=1)
     self.assertEqual(r.store.public_report()[0]['state'],state)
     display=pathlib.Path(p)/'display.json'
     if damaged is None:display.unlink()
     elif damaged=='drop_downloads':
      data=json.loads(display.read_text());data['downloads']=[];display.write_text(json.dumps(data))
     else:display.write_text(damaged)
     r=m.Runtime(p,config,b);s=r.snapshot(now=2)
     self.assertIn('提交展示记录不完整',str(s['issues']));self.assertNotIn('downloads',s['totals']);self.assertNotIn('SECRET',str(s))
     calls=[];b.exists=lambda payload:calls.append('exists') or False;b.submit=lambda payload:calls.append('submit') or 'a'*40
     b.items={'f':[{'id':'other','title':'Show S01E01 CR','source':'CR'}]};r.run(now=9999)
     self.assertEqual(calls,[]);self.assertEqual(r.store.public_report()[0]['state'],state)
     s=m.Runtime(p,config,b).snapshot(now=10000)
     self.assertIn('提交展示记录不完整',str(s['issues']));self.assertNotIn('downloads',s['totals'])
 def test_lost_existing_record_is_not_relabelled_as_a_download(self):
  m=self.runtime();b=self.backend();b.existing=True;config={'feeds':[{'id':'f','enabled':True,'name':'一'}]}
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,config,b);r.run(now=0);b.items={'f':[{'id':'first','title':'Show S01E01 CR','source':'CR'}]};r.run(now=1)
   (pathlib.Path(p)/'display.json').unlink();s=m.Runtime(p,config,b).snapshot(now=2)
   self.assertNotEqual(s['history'][0]['status'],'submitted');self.assertEqual(s['downloads'],[])
 def test_corrupt_display_preserves_pending_candidate_for_later_selection(self):
  m=self.runtime();b=self.backend();config={'feeds':[{'id':'f','enabled':True,'name':'一'}]}
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,config,b);r.run(now=0);b.items={'f':[{'id':'first','title':'Show S01E01 LINETV','source':'LINETV'}]};r.run(now=1)
   self.assertEqual(b.sent,[]);(pathlib.Path(p)/'display.json').write_text('{broken')
   s=m.Runtime(p,config,b).run(now=1801)
   self.assertEqual(len(b.sent),1);self.assertEqual(s['downloads'][0]['feed'],'一')
   self.assertIn('提交展示记录不完整',str(s['issues']));self.assertNotIn('downloads',s['totals'])
 def test_unknown_submission_is_visible_and_never_retried(self):
  m=self.runtime();b=self.backend();b.raise_submit=True;feeds=[{'id':'f','enabled':True,'name':'一'}]
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,{'feeds':feeds},b);r.run(now=0);b.items={'f':[{'id':'n','title':'X CR','source':'CR'}]};s=r.run(now=1);self.assertEqual(s['totals']['attention'],1);self.assertNotIn('secret',str(s));s=r.run(now=9999);self.assertEqual(s['totals']['downloads'],0)
 def test_old_pending_display_after_successful_submit_is_incomplete(self):
  m=self.runtime();b=self.backend();config={'feeds':[{'id':'f','enabled':True,'name':'一'}]}
  with tempfile.TemporaryDirectory() as p:
   r=m.Runtime(p,config,b);r.run(now=0)
   b.items={'f':[{'id':'first','title':'Show S01E01 LINETV','source':'LINETV'}]};r.run(now=1)
   from unittest.mock import patch
   with patch.object(r,'_write',side_effect=OSError('synthetic write failure')):
    with self.assertRaises(OSError):r.run(now=1801)
   self.assertEqual(len(b.sent),1)
   self.assertEqual(r.store.public_report()[0]['state'],'submitted')
   snapshot=m.Runtime(p,config,b).snapshot(now=1802)
   self.assertNotIn('downloads',snapshot['totals'])
   self.assertIn('提交展示记录不完整',str(snapshot['issues']))
   r.run(now=9999);self.assertEqual(len(b.sent),1)
if __name__=='__main__':unittest.main()
