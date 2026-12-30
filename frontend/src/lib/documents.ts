export type Resource = {
  id: string;
  title: string;
  tags: string[];
  source_type: "pdf" | "note" | "website" | "youtube";
  source_url?: string | null;
  created_at: string;
  status: "pending" | "processing" | "completed" | "failed";
  error: string | null;
  chunk_count: number;
  progress?: {
    stage: string;
    started_at: number;
    elapsed: number;
    processed: number;
    total?: number;
  };
};
export type Detail = Resource & {
  body: string | null;
  source_info?: {
    preferred_language?: string;
    language?: string;
    mixed_script?: boolean;
    caption_type?: string;
    segment_count?: number;
    thumbnail?: string;
    author?: string;
    publisher?: string;
    published?: string;
    captions_url?: string;
    transcript?: string;
    timed?: boolean;
  } | null;
  summary?: { text: string; sources: import("./chat").Source[] } | null;
  preview: { seconds?: number | null; page: number | null; content: string }[];
};
export type Config = { provider: "local" | "gemini"; max_pdf_mb: number };
export const processing = (item: Resource) =>
  ["pending", "processing"].includes(item.status);

export function documents<T>(path?: string): Promise<T>;
export function documents(
  path: string,
  method: string,
  body?: FormData | object,
): Promise<unknown>;
export async function documents(
  path = "",
  method = "GET",
  body?: FormData | object,
): Promise<unknown> {
  const multipart = body instanceof FormData;
  const res = await fetch("/api/v1/documents" + path, {
    method,
    cache: "no-store",
    headers: !body || multipart ? {} : { "Content-Type": "application/json" },
    body: multipart ? body : JSON.stringify(body),
  });
  if (res.status === 401) window.location.replace("/login?expired=1");
  if (!res.ok) {
    const data = await res.json().catch(() => null);
    throw new Error(
      data?.detail || "Unable to reach the library. Please try again.",
    );
  }
  return res.status === 204 ? undefined : res.json();
}
