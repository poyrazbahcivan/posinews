/**
 * Browser ES module loader for the PosiNews v2 C99 embedding heads (WASM).
 *
 * Usage:
 *   const heads = await loadHeads('/assets/heads.wasm', '/assets/manifest.json');
 *   const scores = heads.run(embeddingFloat32Array384);
 */
export async function loadHeads(wasmUrl, manifestUrl) {
  const [manifest, mod] = await Promise.all([
    fetch(manifestUrl).then((r) => {
      if (!r.ok) throw new Error(`Failed to fetch manifest: ${r.status}`);
      return r.json();
    }),
    WebAssembly.instantiateStreaming(fetch(wasmUrl)),
  ]);
  const core = mod.instance.exports;

  function run(embedding) {
    if (embedding.length !== 384) {
      throw new Error(`Expected 384-d embedding, got ${embedding.length}`);
    }
    const input = new Float32Array(core.memory.buffer, core.pn_input(), 384);
    input.set(embedding);
    core.pn_run();
    const logits = new Float32Array(core.memory.buffer, core.pn_output(), manifest.outputs);
    const out = {};
    for (const [name, h] of Object.entries(manifest.heads)) {
      const z = Array.from(logits.slice(h.offset, h.offset + h.size));
      if (z.length === 1) z.unshift(0);
      const m = Math.max(...z);
      const exps = z.map((v) => Math.exp((v - m) / h.T));
      const sum = exps.reduce((a, b) => a + b, 0);
      out[name] = Object.fromEntries(h.labels.map((l, i) => [l, exps[i] / sum]));
    }
    return out;
  }

  return { manifest, run };
}
