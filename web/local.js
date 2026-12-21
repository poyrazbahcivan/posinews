import * as ort from 'onnxruntime-web/wasm'
import {Tokenizer} from '@huggingface/tokenizers'
const path='/assets/'
ort.env.wasm.numThreads=1
ort.env.wasm.wasmPaths=location.origin+path
const get=async name=>(await fetch(path+name)).json()
async function load(){
 const [session,json,meta,module]=await Promise.all([ort.InferenceSession.create(path+'model_quantized.onnx',{executionProviders:['wasm']}),get('tokenizer.json'),get('manifest.json'),WebAssembly.instantiateStreaming(fetch(path+'heads.wasm'))])
 const tokenizer=new Tokenizer(json,{do_lower_case:true,cls_token:'[CLS]',sep_token:'[SEP]',unk_token:'[UNK]',pad_token:'[PAD]',mask_token:'[MASK]'})
 return {session,tokenizer,meta,core:module.instance.exports}
}
let loaded
export async function analyze(text){
 const {session,tokenizer,meta,core}=await (loaded??=load())
 let ids=tokenizer.encode(text).ids
 if(ids.length>128)ids=[...ids.slice(0,127),ids.at(-1)]
 const feed={}
 for(let key of session.inputNames){
 let values=key==='input_ids'?ids:ids.map(()=>key==='attention_mask'?1:0)
 feed[key]=new ort.Tensor('int64',BigInt64Array.from(values,BigInt),[1,ids.length])
 }
 const result=(await session.run(feed))[session.outputNames[0]].data
 const input=new Float32Array(core.memory.buffer,core.pn_input(),384)
 input.fill(0)
 for(let i=0;i<result.length;i++)input[i%384]+=result[i]
 let norm=Math.hypot(...input)||1
 for(let j=0;j<384;j++)input[j]/=norm
 core.pn_run()
 const logits=new Float32Array(core.memory.buffer,core.pn_output(),meta.outputs)
 const answer={}
 for(let [name,h] of Object.entries(meta.heads)){
 let z=[...logits.slice(h.offset,h.offset+h.size)]
 if(z.length===1)z.unshift(0)
 let exp=z.map(t=>Math.exp((t-Math.max(...z))/h.T)),sum=exp.reduce((a,b)=>a+b)
 answer[name]=Object.fromEntries(h.labels.map((l,i)=>[l,exp[i]/sum]))
 }
 answer.terms=[...new Set((text.toLowerCase().match(/[a-z][a-z'-]+/g)||[]).filter(t=>meta.terms.includes(t)))]
 return answer
}
