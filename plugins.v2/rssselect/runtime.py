"""Batch coordination and allowlisted UI facts, independent of Neo services."""
import fcntl,json,os,pathlib,time
from datetime import datetime
from .core import Candidate,FeedPoll,Store
from .ui import _redact_page as _safe_text

class Runtime:
    def __init__(self,path,config,backend):
        self.path=pathlib.Path(path);self.path.mkdir(parents=True,exist_ok=True);os.chmod(self.path,0o700)
        self.config=config;self.backend=backend
        order=tuple('Baha' if s.strip().upper()=='BAHA' else s.strip().upper() for s in config.get('source_order','CR > LINETV > Baha').split('>'))
        self.store=Store(self.path/'selection.sqlite3',wait_anime=int(config.get('wait_anime',30))*60,wait_donghua=int(config.get('wait_donghua',60))*60,wait_series=int(config.get('wait_series',60))*60,source_order=order)

    def _read(self):
        p=self.path/'display.json';empty={'records':{},'downloads':[],'issues':[]}
        try:display=json.loads(p.read_text())
        except FileNotFoundError:
            if self.store.public_report():empty['incomplete']=True
            return empty
        except (OSError,UnicodeError,ValueError):
            return {**empty,'incomplete':True}
        if (not isinstance(display,dict) or not isinstance(display.get('records'),dict)
                or any(not isinstance(row,dict) for row in display['records'].values())
                or any(not isinstance(display.get(key),list) or any(not isinstance(row,dict) for row in display[key]) for key in ('downloads','issues'))):
            return {**empty,'incomplete':True}
        report=self.store.public_report()
        if any(w['work_key'] not in display['records'] for w in report):display['incomplete']=True
        if any(w['state']=='submitted' and display['records'].get(w['work_key'],{}).get('status') not in ('submitted','existing') for w in report):display['incomplete']=True
        if sum(row.get('status')=='submitted' for row in display['records'].values())>len(display['downloads']):display['incomplete']=True
        return display

    def _write(self,display):
        p=self.path/'display.writing';fd=os.open(p,os.O_WRONLY|os.O_CREAT|os.O_TRUNC,0o600)
        with os.fdopen(fd,'w') as f:json.dump(display,f,ensure_ascii=False)
        p.replace(self.path/'display.json')

    def run(self,now=None):
        now=time.time() if now is None else now
        with (self.path/'scan.lock').open('a') as lock:
            fcntl.flock(lock,fcntl.LOCK_EX)
            display=self._read();issues=[];polls=[]
            settled={w['work_key'] for w in self.store.public_report() if w['state'] in ('submitted','unknown')}
            for feed in self.config.get('feeds',[]):
                if not feed.get('enabled'):continue
                try:items=self.backend.fetch(feed)
                except Exception as e:
                    issues.append({'title':'RSS读取未完成','feed':_safe_text(feed.get('name','')),'reason':'读取失败：'+type(e).__name__});polls.append(FeedPoll(feed['id'],[],False));continue
                if not self.store.is_initialized(feed['id']):
                    polls.append(FeedPoll(feed['id'],[Candidate(str(i['id']),None,None,None) for i in items]));continue
                fresh=self.store.fresh_ids(feed['id'],[str(i['id']) for i in items]);candidates=[]
                for item in items:
                    if str(item['id']) not in fresh:continue
                    try:
                        result=self.backend.recognize(item,feed)
                        c=Candidate(str(item['id']),result['tmdbid'],result['season'],result['episode'],tmdb_reliable=True,episode_valid=result['episode_valid'],kind={'anime':'anime','donghua':'donghua','series':'live_action'}[result['category']],source='Baha' if result['source'].upper()=='BAHA' else result['source'],resolution=result['resolution'],neo_priority=result['neo_priority'],payload=result['payload'])
                        if not c.work_key:raise ValueError('无可靠季集')
                        candidates.append(c)
                        if c.work_key not in settled:
                            display['records'][c.work_key]={'title':_safe_text(c.payload.get('title',result['title'])),'episode':f'S{c.season:02d}E{c.episode:02d}','resource_name':_safe_text(result['title']),'feed':_safe_text(feed.get('name','')),'site':_safe_text(c.payload.get('site',''))}
                    except Exception as e:
                        # Only our deliberate safe Held messages are used; arbitrary errors may contain URLs.
                        reason=str(e) if type(e).__name__=='Held' else '识别/规则核验失败：'+type(e).__name__
                        issues.append({'title':_safe_text(item.get('title','')),'feed':_safe_text(feed.get('name','')),'reason':_safe_text(reason)})
                polls.append(FeedPoll(feed['id'],candidates))
            self.store.ingest_batch(polls,now=now)
            for claim in self.store.claim_ready(now=now,active_feeds=[f['id'] for f in self.config.get('feeds',[]) if f.get('enabled')]):
                payload=claim.candidate.payload
                record={'title':_safe_text(payload.get('title','')),'episode':f'S{payload["season"]:02d}E{payload["episode"]:02d}','resource_name':_safe_text(payload.get('item',{}).get('title','')),'feed':_safe_text(payload.get('feed',{}).get('name','')),'site':_safe_text(payload.get('site',''))}
                display['records'][claim.work_key]=record
                try:existing=self.backend.exists(payload)
                except Exception:
                    self.store.record_outcome(claim,'failure',now=now);issues.append({**record,'reason':'库存核验失败，本轮未提交'});continue
                if existing is True:
                    self.store.record_outcome(claim,'success',now=now);record['status']='existing';continue
                if existing is not False:
                    self.store.record_outcome(claim,'failure',now=now);issues.append({**record,'reason':'库存未知，暂不提交'});continue
                try:did=self.backend.submit(payload)
                except Exception:did=None
                if did:
                    self.store.record_outcome(claim,'success',now=now)
                    record['status']='submitted'
                    selected={**record,'title':_safe_text(payload.get('title',record.get('title',''))),'resource_name':_safe_text(payload.get('item',{}).get('title',record.get('resource_name',''))),'status':'submitted','date':datetime.fromtimestamp(now).isoformat(timespec='seconds')}
                    display['downloads'].insert(0,selected)
                else:
                    self.store.record_outcome(claim,'unknown',now=now);issues.append({**record,'reason':'提交结果未知，已阻止自动重试'})
            display['issues']=issues[:100];display['checked_at']=now;self._write(display)
            return self.snapshot(now=now)

    def snapshot(self,now=None):
        now=time.time() if now is None else now;display=self._read();report=self.store.public_report();waiting=[];history=[];issues=list(display.get('issues',[]))
        for work in report:
            record=display.get('records',{}).get(work['work_key'],{'title':work['work_key']})
            if work['state']=='waiting':waiting.append({**record,'remaining':'候选池等待下一轮择优'})
            elif work['state'] in ('unknown','failed'):issues.append({**record,'reason':'提交待确认，不自动重试' if work['state']=='unknown' else '库存核验失败，冷却后有限重试'})
            else:history.append({**record,'status':record.get('status','processed' if display.get('incomplete') else 'submitted')})
        downloads=display.get('downloads',[])
        totals={'feeds_enabled':sum(bool(f.get('enabled')) for f in self.config.get('feeds',[])),'pending':len(waiting),'attention':sum(w['state'] in ('unknown','failed') for w in report)}
        if display.get('incomplete'):
            issues.insert(0,{'title':'提交展示记录不完整','reason':'展示缓存缺失或损坏；提交总数未知，既有选择状态仍保留'})
        else:totals['downloads']=len(downloads)
        return {'totals':totals,'downloads':downloads[:100],'waiting':waiting[:50],'issues':issues[:100],'history':history[:100]}
