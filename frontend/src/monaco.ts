/**
 * Monaco configuration.
 *
 * The editor's prebuilt AMD bundle is copied into `public/monaco/vs` by
 * `scripts/copy-monaco.mjs`, so the packaged desktop app loads it from disk
 * with no network access and no CDN dependency.
 */
import { loader } from "@monaco-editor/react";

loader.config({ paths: { vs: "/monaco/vs" } });
