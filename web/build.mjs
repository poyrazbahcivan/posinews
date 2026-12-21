import {build} from 'esbuild'
import {copyFileSync as cp,mkdirSync,readFileSync} from 'node:fs'
const dest='web/out/'
mkdirSync(dest,{recursive:true})
const copy=(path,name=path.split('/').pop())=>cp(path,dest+name)
for(const f of ['index.html','style.css','sunrise.png'])copy('web/'+f)
for(const f of ['heads.wasm','manifest.json'])copy('engine/build/'+f)
const name=JSON.parse(readFileSync('models/heads/tone.json')).meta.backbone
for(const f of ['tokenizer.json','model_quantized.onnx'])copy('models/backbones/'+name+'/'+f)
for(const f of ['wasm','mjs'])copy('node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.'+f)
copy('node_modules/@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2','public.woff2')
await build({entryPoints:['web/app.js','web/local.js'],bundle:true,minify:true,format:'esm',outdir:dest})
