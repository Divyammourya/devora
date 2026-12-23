import Editor from "@monaco-editor/react";

interface Props {
  path: string | null;
  value: string;
  dirty: boolean;
  onChange: (value: string) => void;
  onSave: () => void;
  saving: boolean;
}

function languageFor(path: string): string {
  const extension = path.split(".").pop()?.toLowerCase() ?? "";
  const map: Record<string, string> = {
    ts: "typescript",
    tsx: "typescript",
    js: "javascript",
    jsx: "javascript",
    py: "python",
    json: "json",
    md: "markdown",
    css: "css",
    html: "html",
    rs: "rust",
    toml: "ini",
    yml: "yaml",
    yaml: "yaml",
    sql: "sql",
  };
  return map[extension] ?? "plaintext";
}

export default function EditorPane({ path, value, dirty, onChange, onSave, saving }: Props) {
  if (!path) {
    return (
      <div className="flex h-full items-center justify-center text-sm text-slate-500">
        Select a file to open it in the editor.
      </div>
    );
  }

  return (
    <div className="flex h-full flex-col">
      <div className="flex items-center justify-between border-b border-ink-700 px-3 py-2">
        <span className="truncate font-mono text-xs text-slate-300">
          {path}
          {dirty && <span className="ml-2 text-accent-400">●</span>}
        </span>
        <button
          type="button"
          onClick={onSave}
          disabled={!dirty || saving}
          className="rounded bg-accent-600 px-3 py-1 text-xs font-medium text-ink-900 disabled:opacity-40"
        >
          {saving ? "Saving…" : "Save"}
        </button>
      </div>
      <div className="min-h-0 flex-1">
        <Editor
          path={path}
          language={languageFor(path)}
          value={value}
          onChange={(next) => onChange(next ?? "")}
          theme="vs-dark"
          options={{
            fontSize: 13,
            minimap: { enabled: false },
            scrollBeyondLastLine: false,
            automaticLayout: true,
          }}
        />
      </div>
    </div>
  );
}
