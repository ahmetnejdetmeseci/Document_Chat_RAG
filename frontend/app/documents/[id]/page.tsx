"use client";

import { useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { FileText, RefreshCw, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ChunkFields } from "@/components/settings-fields";
import { useWorkspace } from "@/components/workspace";
import { api, json, message, pageLabel, type Chunk, type Chunking, type DocumentInfo, type Preview } from "@/lib/api";

function ChunkList({chunks}: {chunks: Chunk[]}) {
  const average = chunks.length ? Math.round(chunks.reduce((sum, row) => sum + row.token_count, 0) / chunks.length) : 0;
  return <div className="source-list">
    <p className="muted">{chunks.length} chunks · {average} tokens on average</p>
    {chunks.map(row => <details className="chunk" key={row.id}>
      <summary><span>Chunk {row.index + 1} · {pageLabel(row.start_page, row.end_page)}</span><span className="score">{row.token_count} tokens</span></summary>
      <div className="passage"><p>{row.text}</p><p className="muted">{row.sentence_count} sentence units · {row.embedding_model}
        {row.boundary_similarity != null && ` · Boundary cosine ${row.boundary_similarity.toFixed(3)} · Distance ${row.boundary_distance?.toFixed(3)}`}</p>
        <p className="muted break-all">ID {row.id}</p></div>
    </details>)}
  </div>;
}

function SimilarityChart({preview}: {preview: Preview}) {
  const values = preview.similarities;
  if (!values.length) return <p className="muted">At least two sentence units are needed for a similarity chart.</p>;
  const x = (i: number) => 50 + i * 650 / Math.max(values.length - 1, 1);
  const y = (score: number) => 20 + (1 - score) * 85;
  return <div className="chart"><svg viewBox="0 0 730 220" role="img" aria-label="Cosine similarity of adjacent sentence windows with the breakpoint line">
    {[1, 0.5, 0, -0.5, -1].map(point => <g key={point}>
      <line x1="50" x2="700" y1={y(point)} y2={y(point)} className="chart-grid"/>
      <text x="4" y={y(point) + 5}>{point}</text>
    </g>)}
    {preview.threshold !== null && <line x1="50" x2="700" y1={y(preview.threshold)} y2={y(preview.threshold)} className="chart-threshold"/>}
    <polyline points={values.map((score, i) => `${x(i)},${y(score)}`).join(" ")} className="chart-series"/>
    {preview.semantic_boundaries.map(index => <circle key={index} cx={x(index - 1)} cy={y(values[index - 1])} r="3" className="chart-point"/>)}
    {values.length === 1 && <circle cx={x(0)} cy={y(values[0])} r="4" className="chart-point"/>}
    <text x="50" y="212">Adjacent sentence windows in document order</text>
  </svg><p className="muted">Cosine similarity · Dashed threshold {preview.threshold?.toFixed(3)} · {preview.semantic_boundaries.length} candidate boundaries</p></div>;
}

export default function DocumentPage() {
  const {id} = useParams<{id: string}>();
  const router = useRouter();
  const {documents, refresh} = useWorkspace();
  const row = documents.find(item => item.id === id);
  const [record, setRecord] = useState<DocumentInfo>();
  const [indexed, setIndexed] = useState<Chunk[]>([]);
  const [settings, setSettings] = useState<Chunking>();
  const [semantic, setSemantic] = useState<Preview>();
  const [fixed, setFixed] = useState<Preview>();
  const [compare, setCompare] = useState(false);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  useEffect(() => {
    setSettings(undefined); setSemantic(undefined); setFixed(undefined); setRecord(undefined); setError(""); setIndexed([]);
  }, [id]);
  useEffect(() => {
    const controller = new AbortController();
    Promise.all([api<DocumentInfo>(`/documents/${id}`, {signal: controller.signal}),
      api<Chunk[]>(`/documents/${id}/chunks`, {signal: controller.signal})])
      .then(([data, chunks]) => {setRecord(data); setSettings(previous => previous || data.chunking); setIndexed(chunks);})
      .catch(error => {if (!controller.signal.aborted) setError(message(error));});
    return () => controller.abort();
  }, [id, row?.status, row?.duration_ms]);
  const active = ["pending", "extracting", "chunking", "embedding", "indexing", "deleting"].includes(record?.status || "");
  async function preview() {
    if (!settings) return;
    setBusy(true); setError("");
    try {
      const payload = (strategy: Chunking["strategy"]) => api<Preview>(`/documents/${id}/preview`, json("POST", {...settings, strategy}));
      const [left, right] = await Promise.all([compare || settings.strategy === "semantic" ? payload("semantic") : undefined,
        compare || settings.strategy === "fixed_size" ? payload("fixed_size") : undefined]);
      setSemantic(left); setFixed(right);
    } catch (error) {setError(message(error));} finally {setBusy(false);}
  }
  async function mutate(action: "delete" | "reindex") {
    if (action === "delete" && !window.confirm("Permanently delete this document and its embeddings?")) return;
    setBusy(true); setError("");
    try {
      if (action === "delete") {await api(`/documents/${id}`, {method: "DELETE"}); router.push("/");}
      else {setRecord(await api<DocumentInfo>(`/documents/${id}/reindex`, json("POST", settings))); setIndexed([]);}
      await refresh();
    } catch (error) {setError(message(error));} finally {setBusy(false);}
  }
  const diagnostic = semantic || fixed;
  return <div className="page-shell">
    <header className="page-header"><div className="heading-icon"><FileText size={23}/></div><h1>{record?.filename || "Document inspection"}</h1>
      {record && <p><span className={`dot ${record.status}`}/> {record.status.replaceAll("_", " ")} · {Math.ceil(record.size / 1024)} KB
        {record.page_count != null && ` · ${record.page_count} pages`}{record.duration_ms != null && ` · ${Math.round(record.duration_ms)} ms processing`}</p>}</header>
    {(error || record?.error) && <p className="error" role="alert">{error || record?.error}</p>}
    {!!record?.ocr_pages.length && <p className="notice">OCR may be required for pages {record.ocr_pages.join(", ")}.</p>}
    {!record && !error && <p role="status">Loading document…</p>}
    {record && settings && <>
      <section className="panel"><h2>Semantic chunking visualizer</h2>
        <form onSubmit={e => {e.preventDefault(); void preview();}}>
          <ChunkFields value={settings} onChange={setSettings}/>
          <label className="check"><input type="checkbox" checked={compare} onChange={e => setCompare(e.target.checked)}/> Compare semantic and fixed-size chunking</label>
          <div className="actions"><Button className="primary" disabled={busy || !record.pages?.some(page => page.text)}>Preview chunks</Button>
            <Button type="button" disabled={busy || active} onClick={() => void mutate("reindex")}><RefreshCw size={16}/> Reindex</Button>
            <Button type="button" className="danger" disabled={busy || (active && record.status !== "deleting")} onClick={() => void mutate("delete")}><Trash2 size={16}/> Delete document</Button></div>
        </form>
      </section>
      {semantic && <section className="panel"><h2>Adjacent window similarity</h2><SimilarityChart preview={semantic}/></section>}
      {diagnostic && <section className="panel"><h2>Preview chunks</h2>
        <div className={semantic && fixed ? "comparison" : ""}>
          {semantic && <div><h3>Semantic</h3><ChunkList chunks={semantic.chunks}/></div>}
          {fixed && <div><h3>Fixed size</h3><ChunkList chunks={fixed.chunks}/></div>}
        </div>
        <details><summary>Sentence units and boundary scores</summary><ol className="sentences">
          {diagnostic.sentences.map((sentence, i) => <li key={i} className={diagnostic.semantic_boundaries.includes(i) ? "boundary" : ""}>
            <span className="muted">{pageLabel(sentence.page, sentence.page)}{i > 0 && diagnostic.similarities[i-1] != null &&
              ` · Cosine ${diagnostic.similarities[i-1].toFixed(3)}`}{diagnostic.semantic_boundaries.includes(i) && " · Candidate boundary"}</span><br/>{sentence.text}
          </li>)}
        </ol></details>
      </section>}
      <section className="panel"><h2>Indexed chunks</h2><ChunkList chunks={indexed}/></section>
      <section className="panel"><h2>Extracted text</h2>
        {record.pages?.map((page, index) => <details key={index}><summary>{pageLabel(page.number, page.number)}</summary>
          <div className="passage preserve">{page.text || "No extractable text"}</div></details>)}
        {!record.pages?.length && <p className="muted">Extracted pages will appear after processing.</p>}
      </section>
    </>}
  </div>;
}
