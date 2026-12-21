"""Recompute story assignments in an independent copy of a local snapshot."""
import sys
from pathlib import Path
from posinews import db,pipeline
from posinews.ml.analyze import Analyzer
src,dest=map(Path,sys.argv[1:])
if dest.exists():raise SystemExit("Choose a new destination")
con=db.connect(dest)
db.connect(src,readonly=True).backup(con)
con.execute("DELETE FROM stories")
con.execute("UPDATE articles SET story_id=NULL,model_version=?",(Analyzer().version,))
pipeline.cluster(con,[r[0] for r in con.execute("SELECT id FROM articles")])
con.commit()
