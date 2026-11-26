"use client";

import { Activity, Braces, FileText, Layers } from "lucide-react";
import { pageLabel, type Inspection } from "@/lib/api";

export function Inspector({result, selected, compact = false}: {result?: Inspection; selected?: string; compact?: boolean}) {
  return <aside className={`inspector ${compact ? "compact" : ""}`}>
    <div className="inspector-heading"><Activity size={18}/><h2>RAG inspector</h2></div>
    {!result ? <div className="inspector-empty"><Layers size={24}/><p>Retrieved passages and the exact model prompt will appear here after you ask a question.</p></div> : <>
      <div className="metrics">
        <div><strong>{result.sources.length}</strong><span>Passages</span></div>
        <div><strong>{Math.round(result.retrieval_ms)} ms</strong><span>Retrieval</span></div>
        <div><strong>{result.generation_ms == null ? "—" : `${(result.generation_ms / 1000).toFixed(1)} s`}</strong><span>Generation</span></div>
      </div>
      {result.embedding_dimension != null && <p className="muted">Query embedding · {result.embedding_dimension} dimensions</p>}
      <div className="source-list">{result.sources.map(source => <details key={source.id} open={selected === source.source_id || undefined}>
        <summary><span className="source-title"><FileText size={15}/><b>{source.source_id}</b><span className="truncate">{source.document_name}</span></span><span className="score">{source.score.toFixed(3)}</span></summary>
        <div className="passage"><p className="muted">Rank {source.rank} · {pageLabel(source.start_page, source.end_page)} · {source.token_count} tokens</p><p>{source.text}</p></div>
      </details>)}</div>
      <details><summary><Braces size={16}/> Constructed context</summary><pre>{result.context || "(empty)"}</pre></details>
      <details><summary><Braces size={16}/> Final augmented prompt</summary><pre>{JSON.stringify(result.prompt, null, 2)}</pre></details>
    </>}
  </aside>;
}
