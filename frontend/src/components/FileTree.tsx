import type { FileNode } from "../types";

interface Props {
  nodes: FileNode[];
  selected: string | null;
  onSelect: (path: string) => void;
}

function Node({
  node,
  depth,
  selected,
  onSelect,
}: {
  node: FileNode;
  depth: number;
  selected: string | null;
  onSelect: (path: string) => void;
}) {
  const isSelected = node.path === selected;
  return (
    <div>
      <button
        type="button"
        onClick={() => !node.is_dir && onSelect(node.path)}
        className={`flex w-full items-center gap-1.5 rounded px-2 py-1 text-left text-xs ${
          isSelected ? "bg-ink-600 text-accent-400" : "text-slate-300 hover:bg-ink-700"
        } ${node.is_dir ? "cursor-default font-medium text-slate-200" : ""}`}
        style={{ paddingLeft: `${depth * 12 + 8}px` }}
        title={node.path}
      >
        <span className="w-3 shrink-0 text-[10px] text-slate-500">
          {node.is_dir ? "▸" : "·"}
        </span>
        <span className="truncate">{node.name}</span>
      </button>
      {node.children.map((child) => (
        <Node
          key={child.path}
          node={child}
          depth={depth + 1}
          selected={selected}
          onSelect={onSelect}
        />
      ))}
    </div>
  );
}

export default function FileTree({ nodes, selected, onSelect }: Props) {
  if (nodes.length === 0) {
    return (
      <p className="px-3 py-2 text-xs text-slate-500">
        Workspace is empty. Ask the agent to create something.
      </p>
    );
  }
  return (
    <div className="py-1">
      {nodes.map((node) => (
        <Node key={node.path} node={node} depth={0} selected={selected} onSelect={onSelect} />
      ))}
    </div>
  );
}
