"""Out-of-outlet evaluation. Choose the center band using validation outlets only."""
import json
import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.metrics import f1_score
from .heads import Head, REPORTS, HEADS
from .prepare import TABLES,CACHE

def validate():
    df=pd.read_parquet(TABLES/'lean.parquet')
    h=Head.load('lean')
    p=np.load(CACHE/"lean_ensemble.npy")
    df['score']=p[:,2]-p[:,0]
    report={}
    for split in ['valid','test']:
        g=df[df.split==split].groupby('source').agg(score=('score','mean'),target=('label','mean'),n=('label','size'))
        def evaluate(b):
            return f1_score(g.target.round(),np.select([g.score < -b,g.score > b],[0,2],1),average='macro',labels=[0,1,2],zero_division=0)
        if split=='valid':
            band=max(np.arange(.01,.401,.01),key=evaluate)
        report[split]=dict(outlets=len(g),spearman=float(spearmanr(g.score,g.target).statistic),macro_f1=evaluate(band),band=round(float(band),2),min_n=int(g.n.min()),median_n=float(g.n.median()))
    print(report)
    (REPORTS/'outlets.json').write_text(json.dumps(report,indent=2))
    (HEADS/'band.json').write_text(json.dumps({'band':report['valid']['band']}))

if __name__=='__main__': validate()
