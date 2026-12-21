/**
 * Browser ES module loader for the transformer-free PosiNews student (WASM).
 * Scores raw headline strings with zero network requests and zero transformer download.
 *
 * Usage:
 *   const student = await loadStudent('./student.wasm', './student_manifest.json');
 *   const result = student.score('Local team restores wetland habitat');
 */
export async function loadStudent(wasmUrl, manifestUrl) {
  const [manifest, wasmResp] = await Promise.all([
    fetch(manifestUrl).then((r) => {
      if (!r.ok) throw new Error(`Failed to fetch student manifest: ${r.status}`);
      return r.json();
    }),
    fetch(wasmUrl).then((r) => r.arrayBuffer()),
  ]);
  const mod = await WebAssembly.instantiate(wasmResp);
  const core = mod.instance.exports;
  const encoder = new TextEncoder();

  function score(text) {
    const raw = encoder.encode(String(text || ""));
    const n = Math.min(raw.length, manifest.max_bytes);
    const buf = new Uint8Array(core.memory.buffer, core.pn_student_text_buf(), manifest.max_bytes);
    buf.set(raw.subarray(0, n));
    core.pn_student_run_buf(n);
    const logits = new Float32Array(core.memory.buffer, core.pn_student_output(), manifest.outputs);

    const probs = {};
    for (const [name, h] of Object.entries(manifest.heads)) {
      const z = Array.from(logits.slice(h.offset, h.offset + h.size));
      if (z.length === 1) z.unshift(0);
      const m = Math.max(...z);
      const exps = z.map((v) => Math.exp((v - m) / h.T));
      const sum = exps.reduce((a, b) => a + b, 0);
      probs[name] = Object.fromEntries(h.labels.map((l, i) => [l, exps[i] / sum]));
    }
    const toneEntries = Object.entries(probs.tone).sort((a, b) => b[1] - a[1]);
    return {
      tone: toneEntries[0][0],
      impact: +(probs.tone.uplifting - probs.tone.distressing).toFixed(4),
      loaded: +(probs.loaded.loaded ?? 0).toFixed(4),
      clickbait: +(probs.clickbait.yes ?? 0).toFixed(4),
      constructive: +(probs.constructive["1"] ?? 0).toFixed(4),
      polarizing: +(probs.polarizing["1"] ?? 0).toFixed(4),
      lean: +((probs.lean.right ?? 0) - (probs.lean.left ?? 0)).toFixed(4),
      probs,
    };
  }

  return { manifest, score };
}
