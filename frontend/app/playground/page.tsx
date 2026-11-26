"use client";

import { useEffect, useState, type FormEvent } from "react";
import { FlaskConical } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ChunkFields, RagFields } from "@/components/settings-fields";
import { DocumentPicker } from "@/components/document-picker";
import { Inspector } from "@/components/inspector";
import { Markdown } from "@/components/markdown";
import { api, json, message, type Inspection, type Settings } from "@/lib/api";

type Mode = "compare" | "rag" | "baseline" | "retrieve";
type Run = {label: string; result?: Inspection; error?: string};

function Experiment({run}: {run: Run}) {
  const [source, setSource] = useState<string>();
  return <section className="panel"><h2>{run.label}</h2>
    {run.error && <p className="error" role="alert">{run.error}</p>}
    {run.result && <>
      {run.result.answer && <Markdown text={run.result.answer} inspection={run.result} onCitation={setSource}/>}
      <Inspector result={run.result} selected={source} compact/>
    </>}
  </section>;
}

export default function Playground() {
  const [settings, setSettings] = useState<Settings>();
  const [mode, setMode] = useState<Mode>("compare");
  const [question, setQuestion] = useState("");
  const [ids, setIds] = useState<string[] | null>(null);
  const [preview, setPreview] = useState(false);
  const [runs, setRuns] = useState<Run[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {api<Settings>("/settings").then(setSettings).catch(error => setError(message(error)));}, []);
  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!settings || !question.trim()) return;
    setBusy(true); setRuns([]); setError("");
    const modes = mode === "compare" ? ["rag", "baseline"] : [mode];
    try {
      const results = await Promise.all(modes.map(async kind => {
        const label = kind === "rag" ? "With RAG" : kind === "baseline" ? "Without RAG" : "Retrieval only";
        try {
          const rag = kind !== "baseline";
          const result = await api<Inspection>(kind === "retrieve" ? "/retrieve" : "/chat", json("POST", {
            question: question.trim(), document_ids: ids, settings, rag,
            preview_chunking: rag && preview ? settings.chunking : null,
          }));
          return {label, result};
        } catch (error) {return {label, error: message(error)};}
      }));
      setRuns(results);
    } finally {setBusy(false);}
  }
  return <div className="page-shell"><header className="page-header"><div className="heading-icon"><FlaskConical size={23}/></div>
    <h1>RAG playground</h1><p>Run controlled experiments on retrieval, chunking, and generation.</p></header>
    {error && <p className="error" role="alert">{error}</p>}
    {settings && <form className="panel" onSubmit={submit}>
      <label className="field">Question<textarea required rows={3} maxLength={16000} value={question} onChange={e => setQuestion(e.target.value)} placeholder="What would you like to compare?"/></label>
      <div className="actions"><label className="field">Run mode<select value={mode} onChange={e => setMode(e.target.value as Mode)}>
        <option value="compare">Compare with and without RAG</option><option value="rag">RAG enabled</option>
        <option value="baseline">RAG disabled</option><option value="retrieve">Retrieval only</option>
      </select></label><DocumentPicker value={ids} onChange={setIds}/></div>
      <RagFields value={settings} onChange={setSettings}/>
      {mode !== "baseline" && <><label className="check"><input type="checkbox" checked={preview} onChange={e => setPreview(e.target.checked)}/> Retrieve from temporary chunks using these settings</label>
        {preview && <ChunkFields value={settings.chunking} onChange={chunking => setSettings({...settings, chunking})} compact/>}</>}
      <Button className="primary" disabled={busy || !question.trim()}>{busy ? "Running experiment…" : "Run experiment"}</Button>
    </form>}
    <div className={runs.length > 1 ? "comparison" : ""}>{runs.map(run => <Experiment key={run.label} run={run}/>)}</div>
  </div>;
}
