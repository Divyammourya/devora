import { useCallback, useEffect, useMemo, useState } from "react";

import AgentPanel from "./components/AgentPanel";
import EditorPane from "./components/EditorPane";
import FileTree from "./components/FileTree";
import StatusBar from "./components/StatusBar";
import { api } from "./api";
import { useTaskStream } from "./hooks/useTaskStream";
import type { Project, ProjectIndex, TaskDetail } from "./types";

const BUILD_STAMP = "2026-12-23T08:35Z";

export default function App() {
  const [projects, setProjects] = useState<Project[]>([]);
  const [activeProject, setActiveProject] = useState<Project | null>(null);
  const [index, setIndex] = useState<ProjectIndex | null>(null);
  const [openFile, setOpenFile] = useState<string | null>(null);
  const [fileContent, setFileContent] = useState("");
  const [dirty, setDirty] = useState(false);
  const [saving, setSaving] = useState(false);
  const [task, setTask] = useState<TaskDetail | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [report, setReport] = useState<string | null>(null);
  const [backendOnline, setBackendOnline] = useState(false);
  const [version, setVersion] = useState("0.1.0");

  const stream = useTaskStream(task?.id ?? null);

  const refreshProjects = useCallback(async () => {
    try {
      const list = await api.listProjects();
      setProjects(list);
      setBackendOnline(true);
      return list;
    } catch (cause) {
      setBackendOnline(false);
      setError(cause instanceof Error ? cause.message : "Cannot reach the backend");
      return [];
    }
  }, []);

  const refreshIndex = useCallback(async (project: Project) => {
    try {
      setIndex(await api.indexProject(project.id));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Index failed");
    }
  }, []);

  useEffect(() => {
    void (async () => {
      const list = await refreshProjects();
      if (list.length > 0) setActiveProject(list[0]);
    })();
    void api
      .health()
      .then((health) => setVersion(health.version))
      .catch(() => setBackendOnline(false));
  }, [refreshProjects]);

  useEffect(() => {
    if (activeProject) void refreshIndex(activeProject);
  }, [activeProject, refreshIndex]);

  const createProject = async () => {
    const name = window.prompt("Project name");
    if (!name) return;
    try {
      const project = await api.createProject(name);
      setProjects((current) => [project, ...current]);
      setActiveProject(project);
      setError(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not create project");
    }
  };

  const openPath = async (path: string) => {
    if (!activeProject) return;
    try {
      const file = await api.readFile(activeProject.id, path);
      setOpenFile(file.path);
      setFileContent(file.content);
      setDirty(false);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Could not open file");
    }
  };

  const saveFile = async () => {
    if (!activeProject || !openFile) return;
    setSaving(true);
    try {
      await api.writeFile(activeProject.id, openFile, fileContent);
      setDirty(false);
      await refreshIndex(activeProject);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Save failed");
    } finally {
      setSaving(false);
    }
  };

  const runAgent = async (goal: string) => {
    if (!activeProject) return;
    setRunning(true);
    setError(null);
    setReport(null);
    stream.clear();
    try {
      const created = await api.createTask(activeProject.id, goal);
      setTask(created);
      // The websocket is opened by useTaskStream once task.id is set; give it a
      // moment to connect so the first events are not missed.
      await new Promise((resolve) => setTimeout(resolve, 150));
      const result = await api.runTask(created.id);
      setReport(result.report);
      const detail = await api.getTask(created.id);
      setTask(detail);
      await refreshIndex(activeProject);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Agent run failed");
    } finally {
      setRunning(false);
    }
  };

  const stackSummary = useMemo(() => {
    if (!index) return "";
    const frameworks = index.stack.frameworks.join(", ") || "no frameworks detected";
    return `${index.stack.file_count} files · ${frameworks}`;
  }, [index]);

  return (
    <div className="flex h-full flex-col">
      <header className="flex items-center justify-between border-b border-ink-700 px-3 py-2">
        <div className="flex items-center gap-3">
          <h1 className="text-sm font-semibold tracking-wide text-slate-100">
            Devora<span className="text-accent-500">AI</span>
          </h1>
          <select
            value={activeProject?.id ?? ""}
            onChange={(event) => {
              const project = projects.find((p) => p.id === Number(event.target.value));
              if (project) setActiveProject(project);
            }}
            className="rounded border border-ink-600 bg-ink-800 px-2 py-1 text-xs text-slate-200"
          >
            <option value="" disabled>
              Select project
            </option>
            {projects.map((project) => (
              <option key={project.id} value={project.id}>
                {project.name}
              </option>
            ))}
          </select>
          <button
            type="button"
            onClick={createProject}
            className="rounded border border-ink-600 px-2 py-1 text-xs text-slate-300 hover:border-accent-600"
          >
            + New project
          </button>
        </div>
        <span className="font-mono text-[10px] text-slate-500">{stackSummary}</span>
      </header>

      <main className="grid min-h-0 flex-1 grid-cols-[220px_minmax(0,1fr)_360px]">
        <aside className="min-h-0 overflow-y-auto border-r border-ink-700">
          <h2 className="px-3 py-2 text-[11px] uppercase tracking-wide text-slate-500">
            Files
          </h2>
          <FileTree
            nodes={index?.tree ?? []}
            selected={openFile}
            onSelect={(path) => void openPath(path)}
          />
        </aside>

        <section className="min-h-0">
          <EditorPane
            path={openFile}
            value={fileContent}
            dirty={dirty}
            saving={saving}
            onChange={(value) => {
              setFileContent(value);
              setDirty(true);
            }}
            onSave={() => void saveFile()}
          />
        </section>

        <aside className="min-h-0 border-l border-ink-700">
          <AgentPanel
            projectId={activeProject?.id ?? null}
            task={task}
            events={stream.events}
            connected={stream.connected}
            running={running}
            error={error}
            report={report}
            onRun={(goal) => void runAgent(goal)}
          />
        </aside>
      </main>

      <StatusBar
        backendOnline={backendOnline}
        version={version}
        buildStamp={BUILD_STAMP}
        projectRoot={activeProject?.root_path ?? null}
      />
    </div>
  );
}
