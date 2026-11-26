"use client";

import { useEffect, useState } from "react";
import { Save } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ChunkFields, RagFields } from "@/components/settings-fields";
import { api, json, message, type Settings } from "@/lib/api";

export default function SettingsPage() {
  const [settings, setSettings] = useState<Settings>();
  const [error, setError] = useState("");
  const [success, setSuccess] = useState(false);
  const [saving, setSaving] = useState(false);
  useEffect(() => { api<Settings>("/settings").then(setSettings).catch(error => setError(message(error))); }, []);
  return <div className="page-shell"><header className="page-header"><h1>Settings</h1><p>Set defaults for ingestion, retrieval, and local generation.</p></header>
    {error && <p className="error" role="alert">{error}</p>}
    {!settings && !error && <p role="status">Loading settings…</p>}
    {settings && <form onSubmit={async event => {
      event.preventDefault(); setSaving(true); setError(""); setSuccess(false);
      try {setSettings(await api<Settings>("/settings", json("PUT", settings))); setSuccess(true);}
      catch (error) {setError(message(error));} finally {setSaving(false);}
    }}>
      <section className="panel"><h2>Chunking defaults</h2><p className="muted">These apply to future uploads. Open a document to preview and reindex with different settings.</p>
        <ChunkFields value={settings.chunking} onChange={chunking => setSettings({...settings, chunking})}/></section>
      <section className="panel"><h2>Retrieval and generation</h2><RagFields value={settings} onChange={setSettings}/></section>
      <Button className="primary" disabled={saving}><Save size={17}/> Save settings</Button>{success && <span className="success" role="status">Settings saved</span>}
    </form>}
  </div>;
}
