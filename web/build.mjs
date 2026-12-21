import { build } from "esbuild";
import { copyFileSync as cp, existsSync, mkdirSync, readFileSync } from "node:fs";

const dest = "web/out/";
mkdirSync(dest, { recursive: true });
mkdirSync(dest + "data/", { recursive: true });

const copy = (src, name = src.split("/").pop()) => cp(src, dest + name);

copy("web/index.html");
copy("web/src/style.css");
copy("web/fonts/JetBrainsMono-Regular.ttf");
copy("web/fonts/JetBrainsMono-SemiBold.ttf");
copy("node_modules/@fontsource-variable/public-sans/files/public-sans-latin-wght-normal.woff2", "public.woff2");

for (const f of ["heads.wasm", "manifest.json", "student.wasm", "student_manifest.json"]) {
  if (existsSync("engine/build/" + f)) copy("engine/build/" + f);
}

const backbone = JSON.parse(readFileSync("models/heads/tone.json", "utf8")).meta.backbone;
const ftOnnx = "models/encoder/model_int8.onnx";
const ftTok = "models/encoder/tokenizer.json";
const ours = `models/encoders/${backbone}/`;
if (existsSync(ours + "model_quantized.onnx")) {
  copy(ours + "model_quantized.onnx", "model_quantized.onnx");
  copy(ours + "tokenizer.json", "tokenizer.json");
} else if (backbone === "posinews-minilm-ft-v2" && existsSync(ftOnnx) && existsSync(ftTok)) {
  copy(ftOnnx, "model_quantized.onnx");
  copy(ftTok, "tokenizer.json");
} else {
  for (const f of ["tokenizer.json", "model_quantized.onnx"]) {
    copy(`models/backbones/${backbone}/${f}`);
  }
}
for (const ext of ["wasm", "mjs"]) {
  copy(`node_modules/onnxruntime-web/dist/ort-wasm-simd-threaded.${ext}`);
}

await build({
  entryPoints: ["web/src/main.js", "web/src/local.js"],
  bundle: true,
  minify: true,
  format: "esm",
  outdir: dest,
  target: ["es2022"],
});

console.log("Built web/out/ successfully (backbone:", backbone, ").");
