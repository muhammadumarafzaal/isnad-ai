// Copies Silero VAD model + audio worklet into /public/vad (served same-origin).
import { copyFileSync, mkdirSync } from "node:fs";
const src = "node_modules/@ricky0123/vad-web/dist/";
mkdirSync("public/vad", { recursive: true });
for (const f of ["silero_vad_v5.onnx", "vad.worklet.bundle.min.js"]) copyFileSync(src + f, "public/vad/" + f);
console.log("VAD assets copied");
