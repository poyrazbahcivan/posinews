"""Controlled backbone comparison with identical linear probes on validation data."""
import json,time
import numpy as np
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import f1_score
from .prepare import teacher_table,embed,ROOT
from .train_teacher import FIELDS
df=teacher_table()
tr=df.split=='train'
va=df.split=='valid'
r={}
for model in ['all-MiniLM-L6-v2','bge-small-en-v1.5']:
    x=embed('teacher_corpus',df.text.tolist(),model,96)
    scores={}
    for field in FIELDS:
        y=df[field]
        clf=LogisticRegression(C=4,max_iter=500).fit(x[tr],y[tr])
        scores[field]=round(f1_score(y[va],clf.predict(x[va]),average='macro'),4)
    r[model]={'validation_macro_f1':scores,'mean':np.mean(list(scores.values())),'bytes':(ROOT/'models/backbones'/model/'model_quantized.onnx').stat().st_size}
    print(r,flush=True)
(ROOT/'reports/ablation.json').write_text(json.dumps(r,indent=2))
