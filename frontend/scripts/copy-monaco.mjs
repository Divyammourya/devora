/**
 * Copies Monaco's prebuilt AMD bundle into public/ so the editor is served
 * locally (offline-capable desktop app) instead of from a CDN.
 * Bundling Monaco through Vite needs far more memory than this app should.
 */
import { cp, mkdir, rm } from "node:fs/promises";
import { existsSync } from "node:fs";
import path from "node:path";

const source = path.resolve("node_modules/monaco-editor/min/vs");
const target = path.resolve("public/monaco/vs");

if (!existsSync(source)) {
  console.warn("[monaco] node_modules/monaco-editor/min/vs not found; run npm install first");
  process.exit(0);
}

await rm(target, { recursive: true, force: true });
await mkdir(path.dirname(target), { recursive: true });
await cp(source, target, { recursive: true });
console.log(`[monaco] copied static editor assets to ${path.relative(process.cwd(), target)}`);
