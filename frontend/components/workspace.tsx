"use client";

import { createContext, useCallback, useContext, useEffect, useRef, useState, type ReactNode } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { BookOpen, FileText, FlaskConical, Menu, MessageSquare, Moon, Plus, Settings, Sun, Trash2, Upload, X } from "lucide-react";
import { api, json, message, type Conversation, type DocumentInfo } from "@/lib/api";
import { Button } from "@/components/ui/button";

const Context = createContext<{
  documents: DocumentInfo[]; conversations: Conversation[]; refresh: () => Promise<void>;
  upload: () => void; create: () => Promise<Conversation>; online: boolean;
} | null>(null);
export const useWorkspace = () => useContext(Context)!;

export function Workspace({children}: {children: ReactNode}) {
  const [documents, setDocuments] = useState<DocumentInfo[]>([]);
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [error, setError] = useState("");
  const [online, setOnline] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [dark, setDark] = useState(false);
  const [menu, setMenu] = useState(false);
  const input = useRef<HTMLInputElement>(null);
  const router = useRouter();
  const pathname = usePathname();
  const refresh = useCallback(async () => {
    const results = await Promise.allSettled([api<DocumentInfo[]>("/documents"), api<Conversation[]>("/conversations")]);
    if (results[0].status === "fulfilled") setDocuments(results[0].value);
    if (results[1].status === "fulfilled") setConversations(results[1].value);
    setOnline(results.every(result => result.status === "fulfilled"));
  }, []);
  useEffect(() => {
    void refresh();
    const timer = window.setInterval(() => void refresh(), 2500);
    const theme = localStorage.getItem("docuchat-theme");
    setDark(theme === "dark");
    document.documentElement.dataset.theme = theme || "light";
    return () => clearInterval(timer);
  }, [refresh]);
  const upload = () => input.current?.click();
  async function create() {
    const row = await api<Conversation>("/conversations", json("POST", {}));
    await refresh();
    return row;
  }
  async function newChat() {
    try {
      const row = await create();
      setMenu(false);
      router.push(`/?chat=${row.id}`);
    } catch (error) { setError(message(error)); }
  }
  async function deleteChat(id: string) {
    if (!window.confirm("Delete this conversation?")) return;
    try {
      await api(`/conversations/${id}`, {method: "DELETE"});
      if (new URLSearchParams(location.search).get("chat") === id) router.push("/");
      await refresh();
    } catch (error) { setError(message(error)); }
  }
  async function uploadFiles(files: FileList | null) {
    if (!files?.length) return;
    setUploading(true);
    setError("");
    const body = new FormData();
    Array.from(files).forEach(file => body.append("files", file));
    try {
      const results = await api<{filename: string; error?: string}[]>("/documents/upload", {method: "POST", body});
      setError(results.filter(row => row.error).map(row => `${row.filename}: ${row.error}`).join("\n"));
      await refresh();
    } catch (error) {setError(message(error));}
    finally {setUploading(false); if (input.current) input.current.value = "";}
  }
  return <Context.Provider value={{documents, conversations, refresh, upload, create, online}}>
    <div className="workspace">
      <button className="mobile-menu icon-button" onClick={() => setMenu(!menu)} aria-label="Toggle navigation">{menu ? <X size={21}/> : <Menu size={21}/>}</button>
      <aside className={`sidebar ${menu ? "sidebar-open" : ""}`}>
        <Link href="/" className="brand" onClick={() => setMenu(false)}><span className="brand-icon"><BookOpen size={20}/></span> DocuChat</Link>
        <Button className="primary new-chat" onClick={newChat}><Plus size={18}/> New conversation</Button>
        <nav className="side-content">
          <p className="side-heading">Workspace</p>
          <Link className={pathname === "/" ? "active" : ""} href="/" onClick={() => setMenu(false)}><MessageSquare size={17}/> Chat</Link>
          <Link className={pathname === "/playground" ? "active" : ""} href="/playground" onClick={() => setMenu(false)}><FlaskConical size={17}/> RAG playground</Link>
          <p className="side-heading">Conversations</p>
          {!conversations.length && <p className="side-empty">No conversations yet</p>}
          {conversations.map(row => <div className="side-row" key={row.id}><Link href={`/?chat=${row.id}`} onClick={() => setMenu(false)} title={row.title}>{row.title}</Link><button className="icon-button" aria-label={`Delete ${row.title}`} onClick={() => void deleteChat(row.id)}><Trash2 size={14}/></button></div>)}
          <p className="side-heading">Document library</p>
          {documents.map(row => <Link key={row.id} className={pathname.endsWith(row.id) ? "active" : ""} href={`/documents/${row.id}`} onClick={() => setMenu(false)} title={`${row.filename} · ${row.status}`}><FileText size={16}/><span className="truncate">{row.filename}</span><span className={`dot ${row.status}`} aria-label={row.status}/></Link>)}
          <Button className="upload" onClick={upload} disabled={uploading}><Upload size={16}/> {uploading ? "Uploading…" : "Upload documents"}</Button>
        </nav>
        <div className="sidebar-bottom">
          <Link href="/settings" onClick={() => setMenu(false)}><Settings size={17}/> Settings</Link>
          <button className="icon-button" aria-label="Toggle theme" onClick={() => {
            const theme = dark ? "light" : "dark";
            localStorage.setItem("docuchat-theme", theme);
            document.documentElement.dataset.theme = theme;
            setDark(!dark);
          }}>{dark ? <Sun size={18}/> : <Moon size={18}/>}</button>
        </div>
      </aside>
      <input ref={input} type="file" hidden multiple accept=".pdf,.docx,.txt,.md,.markdown" onChange={event => void uploadFiles(event.target.files)}/>
      {error && <div className="toast" role="alert">{error}<button className="icon-button" aria-label="Dismiss" onClick={() => setError("")}><X size={16}/></button></div>}
      <main className="main">{children}</main>
    </div>
  </Context.Provider>;
}
