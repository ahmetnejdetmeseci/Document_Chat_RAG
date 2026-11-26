import type { Metadata } from "next";
import { Workspace } from "@/components/workspace";
import "./globals.css";

export const metadata: Metadata = {
  title: "DocuChat | Local document intelligence",
  description: "Chat with your documents and inspect the local retrieval pipeline.",
};

export default function Layout({children}: {children: React.ReactNode}) {
  return <html lang="en" suppressHydrationWarning><body><Workspace>{children}</Workspace></body></html>;
}
