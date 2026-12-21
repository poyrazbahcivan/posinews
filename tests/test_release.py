import ctypes
import json
import subprocess
from pathlib import Path
from fastapi.testclient import TestClient
from posinews import db
from posinews.api import app, model
from posinews.ml.calm import candidate
from posinews.ingest import parse_feed
from engine.build import verify_manifest

root=Path(__file__).resolve().parents[1]
client=TestClient(app)

def test_release_consistency():
    m=verify_manifest()
    version=m['model_version']
    assert model().version==version
    with db.connect(readonly=True) as c:
        assert {r[0] for r in c.execute('select distinct model_version from articles')}=={version}
        assert c.execute('pragma integrity_check').fetchone()[0]=='ok'
        assert not c.execute('select id from articles where story_id not in (select id from stories) or story_id is null').fetchone()
    assert client.get('/assets/manifest.json').json()['version']==version
    for name in ['meta','edition']:
        assert client.get('/data/'+name+'.json').json()['model_version']==version
    metrics=client.get('/v1/stats').json()['models']
    assert len(metrics)==8
    for name,v in metrics.items():
        assert abs(m['headline_metrics'][name]['test_macro_f1']-v['macro_f1'])<.0001

def test_rendering(tmp_path):
    p=root/'firmware/esp32c3-epaper/main/text.c'
    so=tmp_path/'text.so'
    subprocess.run(['gcc','-Wall','-Werror','-fPIC','-shared',str(p),'-o',str(so)],check=True)
    lib=ctypes.CDLL(str(so))
    fb=(ctypes.c_uint8*4744)()
    lib.epd_clear(fb)
    lib.epd_draw_text(fb,8,38,b'News about science 2026. '*30,1)
    assert sum(v!=255 for v in fb[:4736])>300
    assert not any(fb[4736:])
    payload=client.get('/data/display.json')
    assert 0<len(payload.content)<48*1024
    assert payload.json()['stories']
    assert json.loads((root/'engine/build/student_manifest.json').read_text())['heads']['loaded']['offset']==5

def test_no_literal_or_quoted_rewrite():
    for title in ['Wildfire destroys a village','Hurricane slams the coast','Bomb blasts a building','Fire torches a station','Lawmakers say “Stop!!”']:
        assert candidate(title) is None

def test_feed_dates_and_search():
    xml=b'<rss version="2.0"><channel><item><title>This is a valid headline</title><link>https://example.com/a</link></item></channel></rss>'
    assert not parse_feed('npr',xml)
    assert len(parse_feed('npr',xml.replace(b'</item>',b'<pubDate>Sun, 20 Dec 2026 10:00:00 GMT</pubDate></item>')))==1
    a=client.get('/v1/stories?mode=everything&limit=15').json()
    b=client.get('/v1/stories?mode=everything&limit=15&offset=15').json()
    assert len(a)==len(b)==15 and not {x['id'] for x in a}&{x['id'] for x in b}
    topic=a[0]['topic']
    muted=client.get('/v1/stories',params={'mute':topic}).json()
    assert muted and all(x['topic']!=topic for x in muted)
    assert client.get('/v1/stories',params={'q':'" OR * -('}).status_code==200
