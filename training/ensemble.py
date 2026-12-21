"""Fit a sparse lexical branch and select a blend by validation F1."""
from .prepare import TABLES,CACHE
from .heads import Head,HEADS,REPORTS,metrics
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from scipy.special import softmax
import numpy as np,pandas as pd,json
d=pd.read_parquet(TABLES/'lean.parquet')
tr,va,te=[d.split==s for s in ('train','valid','test')]
v=TfidfVectorizer(ngram_range=(1,2),max_features=50000,min_df=3,sublinear_tf=True)
c=LogisticRegression(C=4,class_weight='balanced',solver='saga',random_state=42,max_iter=500).fit(v.fit_transform(d.text[tr]),d.label[tr])
z=c.decision_function(v.transform(d.text))
h=Head.load('lean')
p=h.proba(np.load(CACHE/f"lean.{h.meta['backbone']}.160.npy"))
def mix(w,t):return (1-w)*p+w*softmax(z/t,axis=1)
def score(q,mask):return metrics(q[mask],d.label[mask].to_numpy(),h.labels)
grid=[(score(mix(w,t),va)['macro_f1'],w,t) for w in np.arange(0,1.01,.1) for t in (1,2,3,4,5)]
_,w,t=max(grid)
q=mix(w,t)
r=dict(weight=w,temperature=t,valid=score(q,va),test=score(q,te))
print(r)
(REPORTS/'ensemble.json').write_text(json.dumps(r,indent=2))
np.save(CACHE/'lean_ensemble.npy',q)
(CACHE/'sparse.json').write_text(json.dumps(dict(weight=w,T=t,terms=v.get_feature_names_out().tolist(),idf=v.idf_.round(7).tolist(),W=c.coef_.round(7).tolist(),b=c.intercept_.tolist()),separators=(',',':')))
