"""Build PosiNews v2 C99 embedding heads + transformer-free student across targets.

Targets:
  - x86_64 host: native.so, student.so, pn-bench
  - wasm32-freestanding: heads.wasm, student.wasm
  - ARM Cortex-M4 (thumb-freestanding-eabi): heads_cortex_m4.o, student_cortex_m4.o
  - RISC-V rv32imc / ESP32-C3 (riscv32-freestanding): heads_riscv32.o, student_riscv32.o

Verifies manifest hashes (if models/MANIFEST.json exists), runs full parity checks
(Python vs native C vs fixed-point C vs WASM via Node), measures flash/RAM sizes
via `size`, measures host latencies, and writes reports/engine.json.

  python -m engine.build
"""
from __future__ import annotations

import ctypes
import hashlib
import json
import subprocess
import sys
import time
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from posinews.ml.analyze import Analyzer, _softmax  # noqa: E402
from training.prepare import teacher_table  # noqa: E402
from training.student import hash_features_py  # noqa: E402

BUILD = ROOT / "engine" / "build"
INC = ROOT / "engine" / "include"
SRC = ROOT / "engine" / "src"


def sha256_file(p: Path) -> str:
    h = hashlib.sha256()
    with p.open("rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def verify_manifest() -> dict | None:
    mp = ROOT / "models" / "MANIFEST.json"
    if not mp.exists():
        return None
    manifest = json.loads(mp.read_text())
    for rel, info in manifest.get("files", {}).items():
        p = ROOT / rel
        if not p.exists():
            raise FileNotFoundError(f"Manifest file missing: {rel}")
        actual = sha256_file(p)
        if actual != info["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {rel}: expected {info['sha256'][:12]}, got {actual[:12]}")
    return manifest


def emit_array(name: str, x: np.ndarray, ctype: str = "float") -> str:
    if ctype == "int8_t":
        vals = ",".join(str(int(v)) for v in x.ravel())
    else:
        vals = ",".join(f"{float(v):.8g}f" for v in x.ravel())
    return f"static const {ctype} {name}[] = {{{vals}}};"


def generate_heads_headers(analyzer: Analyzer) -> tuple[dict, int]:
    manifest = {"version": analyzer.version, "heads": {}, "terms": list(analyzer.lexicon),
                "backbone": analyzer.encoder.cfg.name, "pooling": analyzer.encoder.pooling}
    code, arrays = [], []
    offset = 0
    for name, h in analyzer.heads.items():
        layers = [(h.W, h.b)]
        if h.kind == "mlp":
            layers.append((h.W2, h.b2))
        for i, (w, b) in enumerate(layers):
            m, n = w.shape
            assert n <= 384 and (i == len(layers) - 1 or m <= 384), f"Layer {name}{i} exceeds static buffer"
            scale = np.maximum(np.abs(w).max(axis=1) / 127.0, 1e-12)
            q = np.clip(np.rint(w / scale[:, None]), -127, 127).astype(np.int8)
            key = f"{name}{i}"
            arrays.append(emit_array(f"{key}w", q, "int8_t"))
            arrays.append(emit_array(f"{key}s", scale, "float"))
            arrays.append(emit_array(f"{key}b", b, "float"))
            src = "pn_hid_buf" if i else "pn_in_buf"
            dest = f"pn_out_buf + {offset}" if i == len(layers) - 1 else "pn_hid_buf"
            relu = int(dest == "pn_hid_buf")
            code.append(f"PN_LAYER({src}, {dest}, {key}w, {key}s, {key}b, {n}, {m}, {relu});")
        manifest["heads"][name] = {"offset": offset, "size": m, "T": h.T, "labels": h.labels}
        offset += m
    manifest["outputs"] = offset
    (BUILD / "manifest.json").write_text(json.dumps(manifest))
    (BUILD / "weights.h").write_text(f"#define PN_OUTPUTS {offset}\n" + "\n".join(arrays) + "\n")
    (BUILD / "layers.h").write_text("\n".join(code) + "\n")
    return manifest, offset


def generate_student_headers() -> tuple[dict, dict]:
    sp = ROOT / "models" / "student" / "student_int8.json"
    if not sp.exists():
        raise FileNotFoundError("models/student/student_int8.json missing; run python -m training.student")
    data = json.loads(sp.read_text())
    buckets = int(data["buckets"])
    max_bytes = int(data["max_bytes"])

    w_rows, scales, biases = [], [], []
    manifest = {"version": data["version"], "buckets": buckets, "max_bytes": max_bytes, "heads": {}}
    offset = 0
    for name, h in data["heads"].items():
        q = np.asarray(h["weights_q8"], dtype=np.int8)
        s = np.asarray(h["scales"], dtype=np.float32)
        b = np.asarray(h["biases"], dtype=np.float32)
        # Binary heads only need row 1 (row 0 logit is fixed at 0), halving flash size
        if len(h["labels"]) == 2 and q.shape[0] == 2:
            q = q[1:2]
            s = s[1:2]
            b = b[1:2]
        m = q.shape[0]
        w_rows.append(q)
        scales.append(s)
        biases.append(b)
        manifest["heads"][name] = {"offset": offset, "size": int(m), "T": float(h["temperature"]), "labels": h["labels"]}
        offset += int(m)
    manifest["outputs"] = offset

    W_all = np.vstack(w_rows)
    s_all = np.concatenate(scales)
    b_all = np.concatenate(biases)

    hdr = [
        f"#define PN_STUDENT_BUCKETS {buckets}",
        f"#define PN_STUDENT_MAX_BYTES {max_bytes}",
        f"#define PN_STUDENT_OUTPUTS {offset}",
        emit_array("PN_STUDENT_W", W_all, "int8_t"),
        emit_array("PN_STUDENT_SCALE", s_all, "float"),
        emit_array("PN_STUDENT_BIAS", b_all, "float"),
        "",
    ]
    (BUILD / "student_weights.h").write_text("\n".join(hdr))
    (BUILD / "student_manifest.json").write_text(json.dumps(manifest))
    return data, manifest


def run_cmd(*args):
    subprocess.run(list(args), check=True, cwd=BUILD)


def parse_size(obj_name: str) -> dict:
    out = subprocess.check_output(["size", obj_name], cwd=BUILD, text=True).splitlines()[-1].split()
    return {"text": int(out[0]), "data": int(out[1]), "bss": int(out[2])}


def node_wasm_heads_parity(X: np.ndarray, heads_manifest: dict, ref_probs: dict) -> dict:
    tmp_in = BUILD / "_test_emb.bin"
    tmp_in.write_bytes(X[:100].astype(np.float32).tobytes())
    js = f"""
import fs from 'node:fs';
const wasm = fs.readFileSync('heads.wasm');
const buf = fs.readFileSync('_test_emb.bin');
const mod = await WebAssembly.instantiate(wasm);
const core = mod.instance.exports;
const n = 100, outSz = {heads_manifest['outputs']};
const out = new Float32Array(n * outSz);
for (let i = 0; i < n; i++) {{
  const emb = new Float32Array(buf.buffer, buf.byteOffset + i * 384 * 4, 384);
  const inp = new Float32Array(core.memory.buffer, core.pn_input(), 384);
  inp.set(emb);
  core.pn_run();
  const y = new Float32Array(core.memory.buffer, core.pn_output(), outSz);
  out.set(y, i * outSz);
}}
fs.writeFileSync('_test_wasm_out.bin', Buffer.from(out.buffer));
"""
    subprocess.run(["node", "--input-type=module", "-e", js], check=True, cwd=BUILD)
    arr = np.fromfile(BUILD / "_test_wasm_out.bin", dtype=np.float32).reshape(100, heads_manifest["outputs"])
    tmp_in.unlink(missing_ok=True)
    (BUILD / "_test_wasm_out.bin").unlink(missing_ok=True)
    max_diff = 0.0
    for name, d in heads_manifest["heads"].items():
        z = arr[:, d["offset"] : d["offset"] + d["size"]]
        if d["size"] == 1:
            z = np.c_[np.zeros(len(z)), z]
        p = _softmax(z / d["T"])
        max_diff = max(max_diff, float(np.abs(p - ref_probs[name][:100]).max()))
    return {"n": 100, "max_abs_prob_diff_vs_python": round(max_diff, 6)}


def node_wasm_student_parity(texts: list[str], stu_manifest: dict, py_logits: np.ndarray) -> dict:
    payload = BUILD / "_test_texts.json"
    payload.write_text(json.dumps(texts))
    js = f"""
import fs from 'node:fs';
const wasm = fs.readFileSync('student.wasm');
const texts = JSON.parse(fs.readFileSync('_test_texts.json', 'utf8'));
const mod = await WebAssembly.instantiate(wasm);
const core = mod.instance.exports;
const enc = new TextEncoder();
const maxB = {stu_manifest['max_bytes']}, outSz = {stu_manifest['outputs']};
const out = new Float32Array(texts.length * outSz);
for (let i = 0; i < texts.length; i++) {{
  const raw = enc.encode(texts[i]);
  const n = Math.min(raw.length, maxB);
  const buf = new Uint8Array(core.memory.buffer, core.pn_student_text_buf(), maxB);
  buf.set(raw.subarray(0, n));
  core.pn_student_run_buf(n);
  const y = new Float32Array(core.memory.buffer, core.pn_student_output(), outSz);
  out.set(y, i * outSz);
}}
fs.writeFileSync('_test_stu_wasm.bin', Buffer.from(out.buffer));
"""
    subprocess.run(["node", "--input-type=module", "-e", js], check=True, cwd=BUILD)
    arr = np.fromfile(BUILD / "_test_stu_wasm.bin", dtype=np.float32).reshape(len(texts), stu_manifest["outputs"])
    payload.unlink(missing_ok=True)
    (BUILD / "_test_stu_wasm.bin").unlink(missing_ok=True)
    diff = np.abs(arr - py_logits)
    return {
        "n": len(texts),
        "max_abs_logit_diff": round(float(diff.max()), 6),
        "mean_abs_logit_diff": round(float(diff.mean()), 6),
    }


def main() -> None:
    BUILD.mkdir(parents=True, exist_ok=True)
    manifest_info = verify_manifest()
    if manifest_info:
        print(f"Verified models/MANIFEST.json ({manifest_info['model_version']})", flush=True)

    analyzer = Analyzer()
    heads_manifest, offset = generate_heads_headers(analyzer)
    stu_data, stu_manifest = generate_student_headers()

    cflags_common = ["-O3", "-std=c99", f"-I{INC}", "-I."]
    zig = [sys.executable, "-m", "ziglang", "cc"]

    print("Compiling host x86_64 libraries & benchmark CLI...", flush=True)
    run_cmd("gcc", *cflags_common, "-fPIC", "-shared", str(SRC / "heads.c"), "-o", "native.so")
    run_cmd("gcc", *cflags_common, "-fPIC", "-shared", str(SRC / "student.c"), "-o", "student.so")
    run_cmd("gcc", *cflags_common, str(SRC / "heads.c"), str(SRC / "student.c"), str(SRC / "cli.c"), "-o", "pn-bench")

    print("Compiling WASM modules...", flush=True)
    run_cmd(
        *zig, "-target", "wasm32-freestanding", *cflags_common, "-nostdlib",
        "-Wl,--no-entry", "-Wl,--export=pn_init", "-Wl,--export=pn_run",
        "-Wl,--export=pn_run_fixed", "-Wl,--export=pn_input",
        "-Wl,--export=pn_output", "-Wl,--export=pn_output_size", "-Wl,--strip-all",
        str(SRC / "heads.c"), "-o", "heads.wasm",
    )
    run_cmd(
        *zig, "-target", "wasm32-freestanding", *cflags_common, "-nostdlib",
        "-Wl,--no-entry", "-Wl,--export=pn_student_init",
        "-Wl,--export=pn_student_output", "-Wl,--export=pn_student_output_size",
        "-Wl,--export=pn_student_text_buf", "-Wl,--export=pn_student_run_buf",
        "-Wl,--strip-all",
        str(SRC / "student.c"), "-o", "student.wasm",
    )

    print("Cross-compiling Cortex-M4 & RISC-V (ESP32-C3) objects...", flush=True)
    targets = {}
    for tname, triple, cpu in (
        ("cortex_m4", "thumb-freestanding-eabi", "cortex_m4"),
        ("riscv32_rv32imc", "riscv32-freestanding", "generic_rv32+m+c"),
    ):
        ho = f"heads_{tname}.o"
        so = f"student_{tname}.o"
        run_cmd(*zig, "-target", triple, f"-mcpu={cpu}", "-Os", "-std=c99", f"-I{INC}", "-I.", "-ffreestanding", "-c", str(SRC / "heads.c"), "-o", ho)
        run_cmd(*zig, "-target", triple, f"-mcpu={cpu}", "-Os", "-std=c99", f"-I{INC}", "-I.", "-ffreestanding", "-c", str(SRC / "student.c"), "-o", so)
        targets[tname] = {"heads": parse_size(ho), "student": parse_size(so)}

    # Parity & latency: 8-head embedding engine on 600 audit items
    print("Running 600-item parity (Python vs native C vs fixed-point C vs WASM)...", flush=True)
    df = teacher_table()
    df_te = df[df.split == "test"].reset_index(drop=True)
    X = np.load(ROOT / "data/cache/emb" / f"teacher_corpus.{analyzer.encoder.cfg.name}.96.npy")[df.split == "test"]

    lib = ctypes.CDLL(str(BUILD / "native.so"))
    ptr = ctypes.POINTER(ctypes.c_float)
    lib.pn_input.restype = lib.pn_output.restype = ptr
    lib.pn_init()
    in_arr = np.ctypeslib.as_array(lib.pn_input(), shape=(384,))
    out_arr = np.ctypeslib.as_array(lib.pn_output(), shape=(offset,))

    pred_f32, pred_q, t_f32, t_q = [], [], [], []
    for v in X:
        in_arr[:] = v
        t0 = time.perf_counter_ns()
        lib.pn_run()
        t_f32.append((time.perf_counter_ns() - t0) / 1000.0)
        pred_f32.append(out_arr.copy())

        t0 = time.perf_counter_ns()
        lib.pn_run_fixed()
        t_q.append((time.perf_counter_ns() - t0) / 1000.0)
        pred_q.append(out_arr.copy())

    pred_f32 = np.asarray(pred_f32)
    pred_q = np.asarray(pred_q)
    parity, parity_q, ref_probs = {}, {}, {}
    for name, d in heads_manifest["heads"].items():
        ref = analyzer.heads[name].proba(X)
        ref_probs[name] = ref
        zf = pred_f32[:, d["offset"] : d["offset"] + d["size"]]
        zq = pred_q[:, d["offset"] : d["offset"] + d["size"]]
        if d["size"] == 1:
            zf = np.c_[np.zeros(len(zf)), zf]
            zq = np.c_[np.zeros(len(zq)), zq]
        pf = _softmax(zf / d["T"])
        pq = _softmax(zq / d["T"])
        parity[name] = {
            "max_abs": round(float(np.abs(pf - ref).max()), 6),
            "mean_abs": round(float(np.abs(pf - ref).mean()), 6),
            "agreement": round(float((pf.argmax(1) == ref.argmax(1)).mean()), 4),
        }
        parity_q[name] = {
            "max_abs": round(float(np.abs(pq - ref).max()), 6),
            "agreement": round(float((pq.argmax(1) == ref.argmax(1)).mean()), 4),
        }

    wasm_heads_parity = node_wasm_heads_parity(X, heads_manifest, ref_probs)

    # Parity & latency: transformer-free student (Python vs C vs WASM)
    print("Running student parity (Python vs native C vs WASM)...", flush=True)
    slib = ctypes.CDLL(str(BUILD / "student.so"))
    slib.pn_student_output.restype = ptr
    slib.pn_student_init()
    sout = np.ctypeslib.as_array(slib.pn_student_output(), shape=(stu_manifest["outputs"],))

    sample_texts = df_te.title.tolist()[:200]
    W_stu, b_stu = [], []
    for name, h in stu_data["heads"].items():
        q = np.asarray(h["weights_q8"], dtype=np.float32)
        s = np.asarray(h["scales"], dtype=np.float32)
        b = np.asarray(h["biases"], dtype=np.float32)
        if len(h["labels"]) == 2 and q.shape[0] == 2:
            q, s, b = q[1:2], s[1:2], b[1:2]
        W_stu.append(q * s[:, None])
        b_stu.append(b)
    W_stu = np.vstack(W_stu)
    b_stu = np.concatenate(b_stu)

    py_logits, c_logits, stu_times = [], [], []
    for txt in sample_texts:
        feats = hash_features_py(txt, stu_manifest["buckets"])
        lg = b_stu.copy()
        for k, v in feats.items():
            lg += W_stu[:, k] * v
        py_logits.append(lg)

        raw = txt.encode("utf-8", errors="ignore")
        t0 = time.perf_counter_ns()
        slib.pn_student_run(raw, len(raw))
        stu_times.append((time.perf_counter_ns() - t0) / 1000.0)
        c_logits.append(sout.copy())

    py_logits = np.asarray(py_logits, dtype=np.float32)
    c_logits = np.asarray(c_logits, dtype=np.float32)
    sdiff = np.abs(c_logits - py_logits)
    stu_wasm_parity = node_wasm_student_parity(sample_texts[:100], stu_manifest, py_logits[:100])

    # Run native CLI benchmark summary
    bench_out = subprocess.check_output([str(BUILD / "pn-bench")], cwd=BUILD, text=True).strip()

    report = {
        "version": analyzer.version,
        "student_version": stu_manifest["version"],
        "n_heads_parity": int(len(X)),
        "heads_median_us": round(float(np.median(t_f32)), 2),
        "heads_p95_us": round(float(np.percentile(t_f32, 95)), 2),
        "heads_fixed_median_us": round(float(np.median(t_q)), 2),
        "student_median_us": round(float(np.median(stu_times)), 2),
        "student_p95_us": round(float(np.percentile(stu_times, 95)), 2),
        "cli_bench": bench_out,
        "wasm_bytes": (BUILD / "heads.wasm").stat().st_size,
        "student_wasm_bytes": (BUILD / "student.wasm").stat().st_size,
        "overflow_proof": {
            "max_n": 384,
            "max_weight_q": 127,
            "max_act_q": 32767,
            "worst_case_abs_acc": 384 * 127 * 32767,
            "int32_max": 2147483647,
            "headroom_pct": round((1 - (384 * 127 * 32767) / 2147483647) * 100, 1),
        },
        "parity": parity,
        "parity_fixed": parity_q,
        "parity_wasm_heads": wasm_heads_parity,
        "student_parity_c_vs_py": {
            "n": len(sample_texts),
            "max_abs_logit_diff": round(float(sdiff.max()), 6),
            "mean_abs_logit_diff": round(float(sdiff.mean()), 6),
        },
        "student_parity_wasm_vs_py": stu_wasm_parity,
        "targets": targets,
        "hardware_status": "Cross-compiled for Cortex-M4 and RISC-V rv32imc (ESP32-C3); not flashed on physical hardware.",
    }
    (ROOT / "reports/engine.json").write_text(json.dumps(report, indent=2))
    print(json.dumps({
        "heads_median_us": report["heads_median_us"],
        "student_median_us": report["student_median_us"],
        "wasm_bytes": report["wasm_bytes"],
        "student_wasm_bytes": report["student_wasm_bytes"],
        "targets": targets,
        "student_c_diff": report["student_parity_c_vs_py"],
        "student_wasm_diff": stu_wasm_parity,
    }, indent=2), flush=True)


if __name__ == "__main__":
    main()
