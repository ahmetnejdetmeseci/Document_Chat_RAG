export type Chunking = {
  strategy: "semantic" | "fixed_size"; breakpoint: "fixed" | "percentile";
  similarity_threshold: number; distance_percentile: number; sentence_buffer: number;
  min_tokens: number; max_tokens: number; overlap: number;
};
export type Settings = {
  chunking: Chunking; top_k: number; min_similarity: number; temperature: number;
  context_length: number; max_generation_tokens: number;
};
export type Page = {number: number | null; text: string};
export type DocumentInfo = {
  id: string; filename: string; status: string; chunk_count: number; page_count: number | null;
  size: number; duration_ms: number | null; error: string | null; ocr_pages: number[];
  chunking: Chunking; pages?: Page[];
};
export type Chunk = {
  id: string; document_id: string; document_name?: string; index: number; text: string;
  start_page: number | null; end_page: number | null; token_count: number; sentence_count: number;
  start_sentence: number; end_sentence: number; boundary_similarity: number | null;
  boundary_distance: number | null; embedding_model: string;
};
export type Source = Chunk & {source_id: string; score: number; rank: number};
export type Inspection = {
  sources: Source[]; embedding_dimension: number | null; retrieval_ms: number;
  generation_ms?: number; answer?: string; citations?: string[]; context: string;
  prompt: {role: string; content: string}[];
};
export type Message = {role: "user" | "assistant"; content: string; inspection?: Inspection};
export type Conversation = {id: string; title: string; messages?: Message[]};
export type Preview = {
  sentences: {text: string; page: number | null}[]; similarities: number[];
  threshold: number | null; semantic_boundaries: number[]; chunks: Chunk[];
};

const base = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";

async function checked(path: string, init?: RequestInit) {
  let response: Response;
  try {
    response = await fetch(base + "/api" + path, init);
  } catch {
    throw new Error("Could not reach the local DocuChat backend.");
  }
  if (!response.ok) {
    const detail = (await response.json().catch(() => ({}))).detail;
    throw new Error(typeof detail === "string" ? detail : Array.isArray(detail) ?
      detail.map(row => row.msg).join(", ") : `Request failed (${response.status}).`);
  }
  return response;
}

export const json = (method: string, value: unknown): RequestInit => ({
  method, body: JSON.stringify(value), headers: {"Content-Type": "application/json"},
});

export async function api<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await checked(path, init);
  return response.status === 204 ? undefined as T : response.json();
}

export async function streamChat(body: unknown, onToken: (text: string) => void,
  onRetrieval: (result: Inspection) => void, signal?: AbortSignal): Promise<Inspection> {
  const response = await checked("/chat/stream", {...json("POST", body), signal});
  const reader = response.body!.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    for (;;) {
      const {value, done} = await reader.read();
      if (done) throw new Error("The response stream ended before the answer was saved.");
      buffer += decoder.decode(value, {stream: true});
      let boundary: number;
      while ((boundary = buffer.indexOf("\n\n")) >= 0) {
        const [event, data] = buffer.slice(0, boundary).split("\n");
        buffer = buffer.slice(boundary + 2);
        const payload = JSON.parse(data.slice(6));
        switch (event.slice(7)) {
          case "retrieval": onRetrieval(payload); break;
          case "token": onToken(payload.text); break;
          case "done": return payload;
          case "error": throw new Error(payload.detail);
        }
      }
    }
  } finally {
    await reader.cancel().catch(() => {});
    reader.releaseLock();
  }
}

export function pageLabel(start: number | null, end: number | null) {
  if (start == null) return "Unpaginated";
  return start === end ? `Page ${start}` : `Pages ${start}–${end}`;
}

export const message = (error: unknown) => error instanceof Error ? error.message : String(error);
