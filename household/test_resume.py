# SPDX-License-Identifier: Apache-2.0
"""Linux offline reproduction of the household resume method. Synthetic bindings only."""
from pathlib import Path
import tempfile,os,time,fcntl,json,stat,re
from datetime import datetime,timezone
class Bridge:
    def dock_resume(self,prior):
        # Only refresh HA state. Only retain a pre-existing, manually confirmed session.
        s=self.s
        if s.get('a')!='parter' or s.get('r')!=1: return
        s['m']='Potwierdź parter.'
        try:
            q=json.loads(get_text(REQ))
            if not isinstance(prior,dict) or not isinstance(q,dict):return
            if (set(q)!={'op','f','i','h','id','t'} or q['op']!='confirm' or q['f']!='parter'
                or not re.fullmatch('[a-z0-9]{8,40}',q['id']) or not re.fullmatch('[a-f0-9]{64}',q['h'])
                or prior.get('v')!=2 or prior.get('b')!=0 or prior.get('r')!=0 or prior.get('k')!=q['id']
                or s['k']!='' or q['i']!=10001):return
            for rec in (prior,s):
                if (rec['a']!='parter' or rec['g']!=q['i'] or rec['i']!=q['i'] or rec['u']!=20002
                    or rec['h']!=q['h'] or rec['d']!=6 or rec['p']!=0 or rec['c']!=0):return
            now=time.time()
            times=(q['t'],prior['z'],prior['t'],s['z'])
            if not all(type(t) is int for t in times):return
            if not (0<q['t']<=prior['z']<=prior['t']<s['z']<=now and now-prior['t']<=900 and now-s['z']<=90):return
            wall_guard()
            if any(os.path.lexists(p/'pending.json') for p in (ROOT,BASE/'previous-controller')):return
            pair=['vacuum.example_local','vacuum.example_cloud']
            def snapshot():
                tpl="{% set a=states.vacuum.example_local %}{% set b=states.vacuum.example_cloud %}{{ [as_timestamp(now()),as_timestamp(a.last_reported,0),as_timestamp(b.last_reported,0),a.state,b.state]|to_json }}"
                t,l,x,v,w=json.loads(api('/template',{'template':tpl},raw=True))
                require(v==w=='docked' and abs(time.time()-t)<5,'Dokowanie')
                return t,l,x
            before,l0,x0=snapshot()
            api('/services/homeassistant/update_entity',{'entity_id':pair})
            after,l1,x1=snapshot()
            if not (s['z']<=before<=after and l0<l1 and x0<x1 and before<min(l1,x1) and max(l1,x1)<=after):return
            for entity,at in zip(pair,(l1,x1)):
                v=api('/states/'+entity)
                if (v['state']!='docked' or not prior['t']<at<=time.time() or time.time()-at>150
                    or v['attributes'].get('restored')):return
                if entity.endswith('_local'):
                    a=v['attributes']
                    if (a.get('charging')!='on' or a.get('has_map')!='on' or a.get('remember_map')!='on'
                        or a.get('firmware')!='3.5.3_0017' or a.get('error_code') not in (0,2103,2105)
                        or a.get('map_conflict') or a.get('battery_level',0)<30):return
            with (ROOT/'lock').open('a') as lock:
                fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
                if os.path.lexists(ROOT/'pending.json') or json.loads(get_text(REQ))!=q:return
                wall_guard()
                if os.path.lexists(BASE/'previous-controller'/'pending.json'):return
                if not 0<=time.time()-s['z']<=90:return
                s.update(r=0,k=q['id'],m='Parter w bazie.')
        except Exception:
            s.update(r=1,k='',m='Potwierdź parter.')


def need(x,msg):
 if not x: raise RuntimeError(msg)
require=need
def wall_guard():
 if walls:raise RuntimeError('walls')
REQ='q'
def get_text(k):
 assert k==REQ
 return json.dumps(q)
def api(path,data=None,raw=False):
 global updated_once
 if path=='/template':
  assert raw
  return json.dumps(reports[int(updated_once)])
 if path=='/services/homeassistant/update_entity':
  assert not updated_once and data=={'entity_id':['vacuum.example_local','vacuum.example_cloud']}
  updated_once=True
  if fail:raise RuntimeError('offline')
  return []
 assert path.startswith('/states/vacuum.')
 return live[int(not path.endswith('_local'))]
now=int(time.time())
def sample():
 global q,live,walls,reports,updated_once,fail
 q=dict(op='confirm',f='parter',t=now-6600,i=10001,id='fixture01',h='a'*64)
 old=dict(v=2,t=now-95,z=now-6590,g=q['i'],u=20002,a='parter',i=q['i'],h=q['h'],k=q['id'],p=0,c=0,b=0,d=6,r=0)
 ob=Bridge()
 ob.s={**old,'b':1,'k':'','z':now-4,'r':1,'m':'Sprawdź położenie.'}
 live=[dict(state='docked',last_updated=now-61000,attributes=dict(charging='on',battery_level=100,firmware='3.5.3_0017',error_code=2105,has_map='on',remember_map='on')),dict(state='docked',last_updated=now-61000,attributes={})]
 reports=[[now-3,now-300,now-61000,'docked','docked'],[now,now-1,now-2,'docked','docked']]
 walls=updated_once=fail=False
 return old,ob
N=0
def verify(o,b,ok=False):
 global N
 b.dock_resume(o)
 assert b.s['r']==(0 if ok else 1),[o,b.s,reports]
 if ok: assert b.s['k']==q['id'] and updated_once
 N+=1
with tempfile.TemporaryDirectory() as d:
 base=BASE=Path(d);ROOT=BASE/'floor-control';ROOT.mkdir()
 verify(*sample(),True)
 for pos,checks in enumerate([dict(k='',b=1,v=1,d=5,t=now-1000,r=1,h='d'*64,c=1,p=1,i=999,a='pietro',z=now),dict(z=now-100,d=5,a='pietro',h='b'*64,p=1,c=1,k='other',i=111),dict(op='refresh',t=now,i=333,id='bbcc',h='c'*64,f='pietro'),dict(state='idle'),dict(state='offline'),dict(charging='off',battery_level=20,firmware='new',error_code=500,has_map='off',remember_map=None,restored=True,map_conflict=True),dict(restored=True)]):
  for key,val in checks.items():
   o,b=sample();[o,b.s,q,*live,live[0]['attributes'],live[1]['attributes']][pos][key]=val;verify(o,b)
 for i,k,v in [(0,3,'idle'),(1,4,'cleaning'),(1,1,now-300),(1,2,now-61000),(1,1,now-4),(1,2,now-3),(1,0,now+10),(1,1,now+1),(0,0,now-30),(1,2,None)]:
  o,b=sample();reports[i][k]=v;verify(o,b)
 o,b=sample();fail=True;verify(o,b)
 o,b=sample();walls=True;verify(o,b)
 o,b=sample();verify(None,b)
 for p in (ROOT,base/'previous-controller'):
  p.mkdir(exist_ok=True)
  o,b=sample();(p/'pending.json').touch();verify(o,b);(p/'pending.json').unlink()
 o,b=sample()
 with (ROOT/'lock').open('a') as lock:
  fcntl.flock(lock,fcntl.LOCK_EX);verify(o,b)
 print(N, 'offline resume checks passed')
