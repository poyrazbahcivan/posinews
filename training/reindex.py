"""Rebuild a separate, version-consistent database from a previous RSS snapshot."""
from pathlib import Path
import sys,time
from posinews import db,pipeline
from posinews.ingest import Item
from posinews.ml.analyze import Analyzer
from posinews.ml.calm import Calm

def rebuild(src,dest):
    if dest.exists():raise FileExistsError(dest)
    old=db.connect(src,readonly=True)
    con=db.connect(dest)
    db.sync_sources(con)
    a=Analyzer()
    live={r[0] for r in con.execute("SELECT id FROM sources WHERE kind!='retired'")}
    items=[Item(*r) for r in old.execute("SELECT id, source_id, url, title, summary, image_url, published_at FROM articles ORDER BY published_at,id") if r[1] in live]
    start=pipeline.now_iso()
    t=time.monotonic()
    ids=pipeline.store_articles(con,items,a,Calm(a))
    t2=time.monotonic()
    pipeline.update_source_stats(con)
    n=pipeline.cluster(con,ids)
    con.execute("""INSERT INTO runs(started_at,finished_at,new_articles,stories_touched,classify_ms,cluster_ms,model_version)
                   VALUES(?,?,?,?,?,?,?)""",(start,pipeline.now_iso(),len(ids),n,round((t2-t)*1000),round((time.monotonic()-t2)*1000),a.version))
    con.commit()
    print(a.version,len(ids),n)
    old.close()
    con.close()
if __name__=='__main__':rebuild(*map(Path,sys.argv[1:]))
