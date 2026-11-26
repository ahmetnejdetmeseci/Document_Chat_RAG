"use client";

import { Files } from "lucide-react";
import { useWorkspace } from "./workspace";

export function DocumentPicker({value, onChange}: {value: string[] | null; onChange: (value: string[] | null) => void}) {
  const {documents} = useWorkspace();
  const ready = documents.filter(document => document.status === "ready");
  const selected = value ?? ready.map(document => document.id);
  const selectedCount = ready.filter(document => selected.includes(document.id)).length;
  return <details className="document-picker"><summary><Files size={16}/>{value === null ? "All ready documents" : `${selectedCount} selected`}</summary>
    <div className="picker-options">
      <label><input type="checkbox" checked={value === null} onChange={e => onChange(e.target.checked ? null : [])}/> Use all ready documents</label>
      {ready.map(document => <label key={document.id}><input type="checkbox" checked={selected.includes(document.id)}
        onChange={e => onChange(e.target.checked ? [...selected, document.id] : selected.filter(id => id !== document.id))}/>{document.filename}</label>)}
      {!ready.length && <p className="muted">Upload a document and wait for indexing.</p>}
    </div>
  </details>;
}
