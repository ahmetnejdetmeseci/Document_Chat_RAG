"use client";

import type { Chunking, Settings } from "@/lib/api";

export function NumericField({label, value, onChange, min, max, step = 1}: {
  label: string; value: number; onChange: (value: number) => void; min: number; max: number; step?: number;
}) {
  return <label className="field">{label}<input required type="number" value={Number.isNaN(value) ? "" : value} min={min} max={max} step={step} onChange={e => onChange(e.target.valueAsNumber)}/></label>;
}

export function ChunkFields({value, onChange, compact = false}: {value: Chunking; onChange: (value: Chunking) => void; compact?: boolean}) {
  const number = (name: keyof Chunking, label: string, min: number, max: number, step?: number) =>
    <NumericField key={name} label={label} value={value[name] as number} min={min} max={max} step={step}
      onChange={next => onChange({...value, [name]: next})}/>;
  return <div className="field-grid">
    <label className="field">Chunking strategy<select value={value.strategy} onChange={e => onChange({...value, strategy: e.target.value as Chunking["strategy"]})}>
      <option value="semantic">Semantic</option><option value="fixed_size">Fixed size</option>
    </select></label>
    {value.strategy === "semantic" && <>
      <label className="field">Breakpoint strategy<select value={value.breakpoint} onChange={e => onChange({...value, breakpoint: e.target.value as Chunking["breakpoint"]})}>
        <option value="fixed">Fixed cosine similarity</option><option value="percentile">Cosine distance percentile</option>
      </select></label>
      {value.breakpoint === "fixed" ? number("similarity_threshold", "Similarity threshold", -1, 1, 0.01) : number("distance_percentile", "Distance percentile", 0, 100, 0.1)}
      {!compact && number("sentence_buffer", "Sentence buffer", 0, 8)}
    </>}
    {!compact && <>
      {number("min_tokens", "Minimum chunk tokens", 1, 8192)}
      {number("max_tokens", "Maximum chunk tokens", 1, 8192)}
      {number("overlap", "Overlap tokens", 0, 8191)}
    </>}
  </div>;
}

export function RagFields({value, onChange}: {value: Settings; onChange: (value: Settings) => void}) {
  const fields = [
    ["top_k", "Top-k retrieval", 1, 30, 1],
    ["min_similarity", "Minimum similarity", -1, 1, 0.01],
    ["temperature", "LLM temperature", 0, 2, 0.01],
    ["context_length", "Context window", 1024, 131072, 1],
    ["max_generation_tokens", "Maximum answer tokens", 1, 32768, 1],
  ] as const;
  return <div className="field-grid">{fields.map(([key, label, min, max, step]) =>
    <NumericField key={key} label={label} value={value[key]} min={min} max={max} step={step}
      onChange={next => onChange({...value, [key]: next})}/>)}</div>;
}
