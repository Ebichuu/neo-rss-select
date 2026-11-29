import importlib.util,json,pathlib,re,sys,types,unittest
from types import SimpleNamespace as NS
from unittest.mock import patch
ROOT=pathlib.Path(__file__).parents[1]/'plugins.v2/rssselect'
pkg=types.ModuleType('backend_test_plugin');pkg.__path__=[str(ROOT)];sys.modules[pkg.__name__]=pkg
s=importlib.util.spec_from_file_location('backend_test_plugin.backend',ROOT/'backend.py');backend=importlib.util.module_from_spec(s);sys.modules[s.name]=backend;s.loader.exec_module(backend)
class Meta:
 def __init__(self,title):
  match=re.search(r'(?i)S(\d+)(?:E(\d+))?',title)
  self.name=title[:match.start()].strip() if match else title
  self.begin_season=int(match[1]) if match else None
  self.episode_list=[int(match[2])] if match and match[2] else []
class Tests(unittest.TestCase):
 def recognition_backend(self):
  calls=[];contexts=[]
  class RecognizedMeta(Meta):
   def __init__(self,title,subtitle=None):
    super().__init__(title);self.season_list=[self.begin_season]
  class MediaChain:
   def recognize_by_meta(self,meta,**kwargs):
    media=NS(tmdb_id=1 if not calls else 999,type='TV',category='日番',title='作品')
    calls.append(media);return media
   def supplement_tmdb_info(self,media,meta):return media
  def make_context(**kwargs):
   context=NS(**kwargs);contexts.append(context);return context
  modules={name:types.ModuleType(name) for name in ('app','app.chain','app.chain.media','app.chain.tmdb','app.core','app.core.metainfo','app.core.context','app.schemas','app.schemas.types')}
  modules['app.chain.media'].MediaChain=MediaChain
  modules['app.chain.tmdb'].TmdbChain=lambda:NS(tmdb_episodes=lambda **k:[{'season_number':1,'episode_number':2}])
  modules['app.core.metainfo'].MetaInfo=RecognizedMeta
  modules['app.core.context'].Context=make_context
  modules['app.core.context'].TorrentInfo=lambda **k:NS(pri_order=1,**k)
  modules['app.schemas.types'].MediaType=NS(TV='TV')
  b=object.__new__(backend.NeoBackend);b.episode_cache={}
  b.plugin=NS(chain=NS(filter_torrents=lambda **k:True));b.site=lambda site_id:{'id':site_id,'name':'测试站'}
  payload={'item':{'title':'Show S01E02 CR 1080p','url':'https://feed.example/download'},'feed':{'id':'f','site_id':1,'name':'一','policy':'anime','rules':[]},'tmdbid':1,'season':1,'episode':2}
  return b,modules,payload,calls,contexts
 def test_context_reuses_the_single_validated_recognition(self):
  b,modules,payload,calls,contexts=self.recognition_backend()
  with patch.dict(sys.modules,modules):context=b.context(payload)
  self.assertEqual(len(calls),1);self.assertEqual(len(contexts),1)
  self.assertIs(context,contexts[0]);self.assertEqual(context.media_info.tmdb_id,payload['tmdbid'])
 def test_recognition_payload_stays_json_serializable(self):
  b,modules,payload,calls,contexts=self.recognition_backend()
  with patch.dict(sys.modules,modules):result=b.recognize(payload['item'],payload['feed'])
  self.assertEqual(json.loads(json.dumps(result['payload']))['tmdbid'],1)
 def test_context_identity_change_is_still_held(self):
  b,modules,payload,calls,contexts=self.recognition_backend();payload['tmdbid']=2
  with patch.dict(sys.modules,modules),self.assertRaises(backend.Held):b.context(payload)
  self.assertEqual(len(calls),1)
 def season_task_backend(self,files):
  b=object.__new__(backend.NeoBackend);b.config={'downloader':'qb'}
  b.context=lambda p:NS(meta_info=NS(name='Show'),media_info=NS(title='Show'))
  b.download=NS(media_exists=lambda *a,**k:None,list_torrents=lambda **k:[NS(title='Show S01',hash='a'*40,downloader='qb')],torrent_files=lambda **k:files)
  return b
 def test_season_only_qb_unknown_file_coverage_is_held(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  unknown=(None,[],[{'name':'Show/video.mkv'}],[{'name':'Show/Show S01E03.mkv'},{'name':'Show/video.mkv'}],[{'name':'Show/readme.txt'}],[{}])
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   for files in unknown:
    with self.subTest(files=files),self.assertRaises(backend.Held):
     self.season_task_backend(files).exists({'season':1,'episode':2})
 def test_season_only_qb_complete_non_target_coverage_is_absent(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   b=self.season_task_backend([{'name':'Show/Show S01E03.mkv'},{'name':'Show/Show S01E04.mp4'},{'name':'Show/notes.nfo'}])
   self.assertIs(b.exists({'season':1,'episode':2}),False)

 def test_season_only_qb_target_confirmed_despite_unknown_files(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   b=self.season_task_backend([{'name':'Show/video.mkv'},{'name':'Show/Show S01E02.mkv'}])
   self.assertIs(b.exists({'season':1,'episode':2}),True)
 def test_season_only_qb_sidecar_cannot_confirm_target(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   b=self.season_task_backend([{'name':'Show/Show S01E03.mkv'},{'name':'Show/Show S01E02.nfo'}])
   self.assertIs(b.exists({'season':1,'episode':2}),False)
 def test_season_only_qb_unknown_task_does_not_hide_confirmed_target(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   b=self.season_task_backend(None)
   b.download.list_torrents=lambda **k:[NS(title='Show S01',hash='a'*40,downloader='qb'),NS(title='Show S01E02',hash='b'*40,downloader='qb')]
   self.assertIs(b.exists({'season':1,'episode':2}),True)
 def test_unrelated_season_only_tasks_do_not_infer_inventory_from_title(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  for title in ('Other Show S01','Show S02'):
   with self.subTest(title=title),patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
    b=self.season_task_backend(None)
    b.download.list_torrents=lambda **k:[NS(title=title,hash='a'*40,downloader='qb')]
    self.assertIs(b.exists({'season':1,'episode':2}),False)
 def test_season_only_qb_task_reads_exact_file_coverage(self):
  m=types.ModuleType('app.core.metainfo');m.MetaInfo=Meta
  from unittest.mock import patch
  b=object.__new__(backend.NeoBackend);b.config={'downloader':'qb'};b.context=lambda p:NS(meta_info=NS(name='Show'),media_info=NS(title='Show'))
  b.download=NS(media_exists=lambda *a,**k:None,list_torrents=lambda **k:[NS(title='Show S01',hash='a'*40,downloader='qb')],torrent_files=lambda **k:[{'name':'Show/Show S01E02.mkv'}])
  with patch.dict(sys.modules,{'app':types.ModuleType('app'),'app.core':types.ModuleType('app.core'),'app.core.metainfo':m}):
   self.assertTrue(b.exists({'season':1,'episode':2}))
if __name__=='__main__':unittest.main()
