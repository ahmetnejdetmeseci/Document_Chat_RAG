"use client";

import { Children, type ReactNode } from "react";
import ReactMarkdown from "react-markdown";
import remarkGfm from "remark-gfm";
import type { Inspection } from "@/lib/api";

export function Markdown({text, inspection, onCitation}: {text: string; inspection?: Inspection; onCitation?: (source: string) => void}) {
  const allowed = new Set(inspection?.citations || []);
  function annotate(children: ReactNode) {
    return Children.map(children, child => typeof child === "string" ? child.split(/(\[S\d+\])/).map((part, index) => {
      const source = part.slice(1, -1);
      return allowed.has(source) && part.startsWith("[")
        ? <button key={index} className="citation" onClick={() => onCitation?.(source)}>{source}</button>
        : part;
    }) : child);
  }
  return <div className="markdown"><ReactMarkdown remarkPlugins={[remarkGfm]} skipHtml components={{
    p: ({children}) => <p>{annotate(children)}</p>,
    li: ({children}) => <li>{annotate(children)}</li>,
    img: ({alt}) => <span>{alt}</span>,
    a: ({children}) => <span>{children}</span>,
  }}>{text}</ReactMarkdown></div>;
}
