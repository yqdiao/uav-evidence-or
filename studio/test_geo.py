"""No API. Exercise positive/negative geographic and evidence cases."""
from collections import defaultdict
import geo_policy as g, engine, diagnose

def test():
    assert g.area('低窪地區')==[]
    assert g.area('本澳')==[]
    assert len(g.area('內港'))==2 and len(g.area('內港南'))==1
    assert g.area('青洲一帶低窪地區')[0]['registry']=='T_ILHA_VERDE'
    assert not g.resolve('預料內港有水浸',['內港'])[0]
    assert not g.resolve('下環街、河邊新街一帶暫時停止供電',['下環街','河邊新街'])[0]
    pairs=defaultdict(list)
    for r in g.network()['intersections']:
        if len(r['names'])==2:pairs[tuple(r['names'])].append(r)
    tested=0
    for a,b in pairs:
        rec=g.junction(a,b)
        if rec:
            out,errors=g.resolve(a+'與'+b+'交界現時出現水浸',[a,b])
            if out:
                assert out[0][0]=='junction' and out[0][1]['osm']==rec['osm']
                tested+=1
    assert tested>50
    assert not g.junction('內港','未辨識道路')
    assert g.resolve('甲街由大樓至車站出現水浸',['甲街'])[1]
    c=g.compile_event(engine.events['2017-08'])
    assert len(c['tasks'])==2
    for t in c['tasks']:
        assert t['rule']=='landmark_segment'
        assert all(a['offset_m']<=60 for a in t['feature']['anchors'])
    r=diagnose.parse(dict(content='{"rows":[[0,"A",["假地名"],"水浸"]]}'),['內港水浸'])
    assert not r
    assert all(row['event'] in engine.events for row in g.labels().values())
    for a in map(g.compile_event,engine.events.values()):
        docs={x['id']:x for x in a['records']}
        assert len({tuple(t['xy']) for t in a['tasks']})==len(a['tasks'])
        for t in a['tasks']:
            assert all(docs[k]['match']!='date_topic_only' and g.labels()[k]['state']=='A' for k in t['evidence'])
    print('PASS geographic rules and',tested,'synthetic junction references')
if __name__=='__main__':test()
