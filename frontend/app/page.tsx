"use client";

import { Suspense, useEffect, useRef, useState, type FormEvent } from "react";
import { useSearchParams } from "next/navigation";
import { ArrowUp, BookOpen, Copy, FileSearch, Upload } from "lucide-react";
import { Button } from "@/components/ui/button";
import { DocumentPicker } from "@/components/document-picker";
import { Inspector } from "@/components/inspector";
import { Markdown } from "@/components/markdown";
import { useWorkspace } from "@/components/workspace";
import { api, message, streamChat, type Conversation, type Inspection, type Message } from "@/lib/api";

export default function Page() {
  return <Suspense><Chat/></Suspense>;
}

function Chat() {
  const query = useSearchParams();
  const conversationId = query.get("chat");
  const {online, documents, upload, create, refresh} = useWorkspace();
  const [messages, setMessages] = useState<Message[]>([]);
  const [question, setQuestion] = useState("");
  const [ids, setIds] = useState<string[] | null>(null);
  const [result, setResult] = useState<Inspection>();
  const [selected, setSelected] = useState<string>();
  const [busy, setBusy] = useState(false);
  const [loading, setLoading] = useState(!!conversationId);
  const [error, setError] = useState("");
  const [copied, setCopied] = useState<number>();
  const list = useRef<HTMLDivElement>(null);
  const inspector = useRef<HTMLDivElement>(null);
  const active = useRef<AbortController | null>(null);
  const created = useRef<string | null>(null);
  useEffect(() => {
    if (conversationId && created.current === conversationId) {
      created.current = null;
      return;
    }
    const controller = new AbortController();
    active.current?.abort();
    setBusy(false);
    setMessages([]);
    setError("");
    setSelected(undefined);
    setResult(undefined);
    setLoading(!!conversationId);
    if (conversationId) api<Conversation>(`/conversations/${conversationId}`, {signal: controller.signal})
      .then(row => {
        setMessages(row.messages || []);
        setResult(row.messages?.at(-1)?.inspection);
      }).catch(error => {if (!controller.signal.aborted) setError(message(error));})
      .finally(() => {if (!controller.signal.aborted) setLoading(false);});
    return () => {controller.abort(); active.current?.abort();};
  }, [conversationId]);
  useEffect(() => { if (list.current) list.current.scrollTop = list.current.scrollHeight; }, [messages]);

  async function ask(event: FormEvent) {
    event.preventDefault();
    if (!question.trim() || busy || loading || !online) return;
    const input = question.trim();
    const controller = new AbortController();
    active.current = controller;
    setQuestion("");
    setError("");
    setResult(undefined);
    setSelected(undefined);
    setBusy(true);
    const old = messages;
    setMessages([...old, {role: "user", content: input}, {role: "assistant", content: ""}]);
    try {
      const id = conversationId || (await create()).id;
      if (controller.signal.aborted) return;
      const final = await streamChat({question: input, document_ids: ids, conversation_id: id}, token => {
        setMessages(previous => [...previous.slice(0, -1), {role: "assistant", content: (previous.at(-1)?.content || "") + token}]);
      }, setResult, controller.signal);
      setMessages([...old, {role: "user", content: input}, {role: "assistant", content: final.answer || "", inspection: final}]);
      setResult(final);
      if (!conversationId) {
        created.current = id;
        window.history.replaceState(null, "", `/?chat=${id}`);
      }
      await refresh();
    } catch (error) {
      if (!controller.signal.aborted) {
        setMessages(old);
        setQuestion(input);
        setError(message(error));
      }
    } finally {
      if (active.current === controller) {active.current = null; setBusy(false);}
    }
  }

  return <div className="chat-layout">
    <section className="chat">
      <header className="topbar"><div><h1>Document chat</h1><p>Ask questions grounded in your library.</p></div><span className="connection"><span className={`dot ${online ? "ready" : "failed"}`}/>{online ? "Backend connected" : "Backend offline"}</span></header>
      <div className="chat-scroll" ref={list}>
        {loading && <p role="status">Loading conversation…</p>}
        {!loading && !messages.length && <div className="welcome">
          <span className="welcome-icon"><BookOpen size={30}/></span>
          <h2>Chat with your documents</h2>
          <p>Ask a question, trace the answer back to its sources, and see exactly what the model reads.</p>
          {documents.some(row => row.status === "ready") ?
            <Button className="welcome-action" onClick={() => setQuestion("What are the main topics in these documents?")}><FileSearch size={18}/> Summarize my documents</Button>
            : <Button className="welcome-action" onClick={upload}><Upload size={18}/> Upload your first document</Button>}
        </div>}
        {messages.map((row, i) => <article key={i} className={`message ${row.role}`}>
          {row.role === "assistant" ? <>
            <span className="message-author"><BookOpen size={16}/> DocuChat</span>
            {row.content ? <Markdown text={row.inspection ? row.content : row.content.replace(/\[S\d+(?:\]|$)/g, "")} inspection={row.inspection} onCitation={id => {
              setResult(row.inspection);
              setSelected(id);
              inspector.current?.scrollIntoView({block: "nearest"});
            }}/> : <p className="muted" role="status">Preparing an answer…</p>}
            {row.inspection && <div className="message-actions">
              <button className="icon-button" onClick={async () => {
                try { await navigator.clipboard.writeText(row.content); setCopied(i); }
                catch (error) {setError(message(error));}
              }} aria-label="Copy answer"><Copy size={15}/>{copied === i && "Copied"}</button>
              <button className="icon-button" onClick={() => {
                setResult(row.inspection); setSelected(undefined); inspector.current?.scrollIntoView({block: "nearest"});
              }}>Inspect retrieval</button>
            </div>}
          </> : <p>{row.content}</p>}
        </article>)}
      </div>
      <div className="composer-wrap">
        {error && <p role="alert" className="error">{error}</p>}
        <form className="composer" onSubmit={ask}>
          <textarea aria-label="Question" value={question} maxLength={16000} placeholder="Ask about your documents…" rows={2}
            onChange={e => setQuestion(e.target.value)} onKeyDown={e => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {e.preventDefault(); e.currentTarget.form?.requestSubmit();}
            }}/>
          <div className="composer-actions"><DocumentPicker value={ids} onChange={setIds}/>
            <Button type="submit" className="primary send" disabled={busy || loading || !question.trim() || !online} aria-label="Send question"><ArrowUp size={20}/></Button>
          </div>
        </form>
        <p className="local-note">Local workspace · Your files and conversations stay on this machine</p>
      </div>
    </section>
    <div ref={inspector} className="inspector-area"><Inspector result={result} selected={selected}/></div>
  </div>;
}
