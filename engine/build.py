"""Generate C arrays and a matching web manifest from the same saved heads."""
from pathlib import Path
import sys,subprocess,ctypes,time,json
import numpy as np
root=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(root))
from posinews.ml.analyze import Analyzer,_softmax
build=root/'engine/build'
build.mkdir(exist_ok=True)
a=Analyzer()
manifest={'version':a.version,'heads':{},'terms':list(a.lexicon)}
code=[];arrays=[];offset=0
def array(name,x,kind='float'):
    arrays.append('static const '+kind+' '+name+'[]={'+','.join(map(str,x.ravel()))+'};')
for name,h in a.heads.items():
    layers=[(h.W,h.b)]
    if h.kind=='mlp':layers.append((h.W2,h.b2))
    for i,(w,b) in enumerate(layers):
        m,n=w.shape
        assert n<=384 and (i==len(layers)-1 or m<=384)
        scale=np.maximum(abs(w).max(axis=1)/127,1e-12)
        key=name+str(i)
        array(key+'w',np.rint(w/scale[:,None]).astype('int8'),'signed char')
        array(key+'s',scale)
        array(key+'b',b)
        src='hidden' if i else 'input'
        dest='output+'+str(offset) if i==len(layers)-1 else 'hidden'
        code.append(f'layer({src},{dest},{key}w,{key}s,{key}b,{n},{m},{int(dest=="hidden")});')
    manifest['heads'][name]=dict(offset=offset,size=m,T=h.T,labels=h.labels)
    offset+=m
manifest['outputs']=offset
(build/'manifest.json').write_text(json.dumps(manifest))
(build/'weights.h').write_text(f'#define OUTPUTS {offset}\n'+'\n'.join(arrays))
(build/'layers.h').write_text('\n'.join(code))
def run(*args):subprocess.run([*args],check=True,cwd=build)
flags=['-O3','-std=c99','-I.','../inference.c']
run('gcc',*flags,'-fPIC','-shared','-o','native.so')
zig=[sys.executable,'-m','ziglang','cc']
run(*zig,'-target','wasm32-freestanding',*flags,'-nostdlib','-Wl,--no-entry','-Wl,--export=pn_run','-Wl,--export=pn_input','-Wl,--export=pn_output','-Wl,--strip-all','-o','heads.wasm')
lib=ctypes.CDLL(str(build/'native.so'))
ptr=ctypes.POINTER(ctypes.c_float)
lib.pn_input.restype=lib.pn_output.restype=ptr
x=np.ctypeslib.as_array(lib.pn_input(),shape=(384,))
y=np.ctypeslib.as_array(lib.pn_output(),shape=(offset,))
import pandas as pd
from training.prepare import teacher_table
df=teacher_table()
X=np.load(root/'data/cache/emb'/f"teacher_corpus.{manifest['heads'] and a.encoder.cfg.name}.96.npy")[df.split=='test']
pred=[];times=[]
for v in X:
    x[:]=v
    start=time.perf_counter_ns()
    lib.pn_run()
    times.append((time.perf_counter_ns()-start)/1000)
    pred.append(y.copy())
parity={}
for name,d in manifest['heads'].items():
    z=np.array(pred)[:,d['offset']:d['offset']+d['size']]
    if d['size']==1:z=np.c_[np.zeros(len(z)),z]
    p=_softmax(z/d['T']);ref=a.heads[name].proba(X)
    parity[name]=dict(max_abs=float(abs(p-ref).max()),mean_abs=float(abs(p-ref).mean()),agreement=float((p.argmax(1)==ref.argmax(1)).mean()))
report=dict(version=a.version,n=len(X),median_us=float(np.median(times)),p95_us=float(np.percentile(times,95)),wasm_bytes=(build/'heads.wasm').stat().st_size,parity=parity,targets={})
for target,cpu in [('thumb-freestanding-eabi','cortex_m4'),('riscv32-freestanding','generic_rv32+m+c')]:
    obj=target+'.o'
    run(*zig,'-target',target,'-mcpu='+cpu,*flags,'-Os','-ffreestanding','-fstack-usage','-c','-o',obj)
    size=subprocess.check_output(['size',obj],cwd=build,text=True).splitlines()[-1].split()
    report['targets'][target]=dict(text=int(size[0]),data=int(size[1]),bss=int(size[2]))
(root/'reports/engine.json').write_text(json.dumps(report,indent=2))
print(report)
