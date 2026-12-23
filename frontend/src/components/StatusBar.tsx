interface Props {
  backendOnline: boolean;
  version: string;
  buildStamp: string;
  projectRoot: string | null;
}

export default function StatusBar({ backendOnline, version, buildStamp, projectRoot }: Props) {
  return (
    <footer className="flex items-center justify-between border-t border-ink-700 px-3 py-1 text-[10px] text-slate-500">
      <span className="flex items-center gap-2">
        <span className={backendOnline ? "text-accent-500" : "text-red-400"}>●</span>
        {backendOnline ? "backend connected" : "backend offline"}
        {projectRoot && <span className="truncate font-mono">{projectRoot}</span>}
      </span>
      <span className="font-mono">
        Devora AI v{version} · build {buildStamp}
      </span>
    </footer>
  );
}
