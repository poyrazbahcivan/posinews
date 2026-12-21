// Fully local in-browser inference:
//   1. Fast transformer-free student (student.wasm, ~115 KB, instant load)
//   2. Full encoder + C99 heads (onnxruntime-web MiniLM int8 + heads.wasm)
import * as ort from "onnxruntime-web/wasm";
import { Tokenizer } from "@huggingface/tokenizers";

const base = "/assets/";
ort.env.wasm.numThreads = 1;
ort.env.wasm.wasmPaths = location.origin + base;

let fullPromise = null;
let studentPromise = null;

async function fetchJson(name) {
  const r = await fetch(base + name);
  if (!r.ok) throw new Error(`Failed to fetch ${name}: ${r.status}`);
  return r.json();
}

function softmaxHeads(logits, meta) {
  const out = {};
  for (const [name, h] of Object.entries(meta.heads)) {
    const z = Array.from(logits.slice(h.offset, h.offset + h.size));
    if (z.length === 1) z.unshift(0);
    const m = Math.max(...z);
    const exps = z.map((v) => Math.exp((v - m) / h.T));
    const sum = exps.reduce((a, b) => a + b, 0);
    out[name] = Object.fromEntries(h.labels.map((l, i) => [l, exps[i] / sum]));
  }
  return out;
}

async function initFull() {
  const [session, tokJson, meta, wasmMod] = await Promise.all([
    ort.InferenceSession.create(base + "model_quantized.onnx", { executionProviders: ["wasm"] }),
    fetchJson("tokenizer.json"),
    fetchJson("manifest.json"),
    WebAssembly.instantiateStreaming(fetch(base + "heads.wasm")),
  ]);
  const tokenizer = new Tokenizer(tokJson, {
    do_lower_case: true,
    cls_token: "[CLS]",
    sep_token: "[SEP]",
    unk_token: "[UNK]",
    pad_token: "[PAD]",
    mask_token: "[MASK]",
  });
  return { session, tokenizer, meta, core: wasmMod.instance.exports };
}

async function initStudent() {
  const [meta, wasmBytes] = await Promise.all([
    fetchJson("student_manifest.json"),
    fetch(base + "student.wasm").then((r) => r.arrayBuffer()),
  ]);
  const wasmMod = await WebAssembly.instantiate(wasmBytes);
  return { meta, core: wasmMod.instance.exports, enc: new TextEncoder() };
}

export async function analyzeStudent(text) {
  const t0 = performance.now();
  const { meta, core, enc } = await (studentPromise ??= initStudent());
  const raw = enc.encode(String(text || ""));
  const n = Math.min(raw.length, meta.max_bytes);
  const buf = new Uint8Array(core.memory.buffer, core.pn_student_text_buf(), meta.max_bytes);
  buf.set(raw.subarray(0, n));
  core.pn_student_run_buf(n);
  const logits = new Float32Array(core.memory.buffer, core.pn_student_output(), meta.outputs);
  const probs = softmaxHeads(logits, meta);
  return {
    engine: "student-wasm",
    version: meta.version,
    elapsed_ms: +(performance.now() - t0).toFixed(2),
    probs,
    terms: [],
  };
}

export async function analyzeFull(text) {
  const t0 = performance.now();
  const { session, tokenizer, meta, core } = await (fullPromise ??= initFull());
  let ids = tokenizer.encode(text).ids;
  if (ids.length > 128) ids = [...ids.slice(0, 127), ids.at(-1)];
  const feed = {};
  for (const key of session.inputNames) {
    const vals = key === "input_ids" ? ids : ids.map(() => (key === "attention_mask" ? 1 : 0));
    feed[key] = new ort.Tensor("int64", BigInt64Array.from(vals, BigInt), [1, ids.length]);
  }
  const hidden = (await session.run(feed))[session.outputNames[0]].data;
  const seqLen = ids.length;
  const input = new Float32Array(core.memory.buffer, core.pn_input(), 384);
  input.fill(0);
  if (meta.pooling === "cls") {
    // CLS pooling (bge family): the first token's hidden state
    for (let j = 0; j < 384; j++) input[j] = hidden[j];
  } else {
    // mean pooling over the token sequence (sentence-transformers MiniLM family)
    for (let t = 0; t < seqLen; t++) {
      const baseIdx = t * 384;
      for (let j = 0; j < 384; j++) input[j] += hidden[baseIdx + j];
    }
    for (let j = 0; j < 384; j++) input[j] /= Math.max(seqLen, 1);
  }
  let normSq = 0;
  for (let j = 0; j < 384; j++) normSq += input[j] * input[j];
  const norm = Math.sqrt(normSq) || 1;
  for (let j = 0; j < 384; j++) input[j] /= norm;

  core.pn_run();
  const logits = new Float32Array(core.memory.buffer, core.pn_output(), meta.outputs);
  const probs = softmaxHeads(logits, meta);
  const termSet = new Set(meta.terms || []);
  const terms = [...new Set((text.toLowerCase().match(/[a-z][a-z'\-]+/g) || []).filter((w) => termSet.has(w)))];

  return {
    engine: `${meta.backbone || "encoder"}-int8+heads-wasm`,
    version: meta.version,
    elapsed_ms: +(performance.now() - t0).toFixed(1),
    probs,
    terms,
  };
}
