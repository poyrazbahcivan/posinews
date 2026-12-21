"""A stratified development sample, labelled by inspection of RSS headlines."""
from .prepare import teacher_table,CACHE,ROOT
import json
import numpy as np
from sklearn.metrics import f1_score,precision_score,recall_score
df=teacher_table()
idx=np.where(df.src.str.startswith('rss:'))[0]
x=np.load(CACHE/'teacher_corpus.all-MiniLM-L6-v2.96.npy')[idx]
s=x@x.T
i,j=np.triu_indices(len(idx),1)
rng=np.random.default_rng(24)
pairs=[]
for lo in np.arange(.45,.95,.05):
    sel=np.where((s[i,j]>=lo)&(s[i,j]<lo+.05))[0]
    for k in rng.choice(sel,min(len(sel),10),replace=False):
        a,b=idx[i[k]],idx[j[k]]
        pairs.append([df.uid[a],df.uid[b],float(s[i[k],j[k]])])
        print(len(pairs)-1,df.title[a][:71],'|',df.title[b][:71])
# Same event, including direct reactions. Similar subjects alone do not qualify.
positive={7,10,12,14,15,23,24,25,27,28,30,31,34,35,36,37,38,39,43,44,45,46,47,48,49,50,51,52,54,55,57,58,59,60,62,64,65,66,70,71,73,74,76,77,78,79,80,81,82,83,84,*range(88,100)}
y=np.array([k in positive for k in range(len(pairs))])
scores=np.array([p[2] for p in pairs])
from posinews.matching import terms,compatible
titles=dict(zip(df.uid,df.title))
scores=np.array([sim if compatible(terms(titles[a]),terms(titles[b]),sim) else 0 for a,b,sim in pairs])
# Use lexical anchors for event identity, then optimize pair F1.
threshold=max((t for t in np.arange(45,96)/100 if t>=.55),key=lambda t:f1_score(y,scores>=t))
pred=scores>=threshold
r=dict(threshold=threshold,development_pairs=len(y),precision=precision_score(y,pred),recall=recall_score(y,pred),f1=f1_score(y,pred),labels='Codex headline review, similarity-stratified, in sample')
(ROOT/'models/heads/clustering.json').write_text(json.dumps(r,indent=2))
print(r)
