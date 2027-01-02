export type Thread = { id: string; title: string; updated_at: string };
export type Source = {
  graph_added?: boolean;
  chunk_id: string;
  document_id: string;
  title: string;
  page: number | null;
  quote: string;
  source_type?: import("./documents").Resource["source_type"];
  source_url?: string | null;
  seconds?: number | null;
};
export type Turn = {
  generated_by?: string | null;
  id?: string;
  role: "user" | "assistant";
  content: string;
  sources: Source[];
  suggestions: string[];
  document_ids: string[];
};
export type History = Thread & { messages: Turn[] };
type Event =
  | { type: "status" | "delta"; text: string }
  | { type: "error"; detail: string }
  | {
      type: "done";
      message_id?: string;
      generated_by?: string | null;
      thread: Thread;
      sources: Source[];
      suggestions: string[];
    };

async function request(
  path: string,
  method: string,
  body?: object,
  signal?: AbortSignal,
) {
  const response = await fetch("/api/v1/" + path, {
    method,
    cache: "no-store",
    signal,
    headers: body ? { "Content-Type": "application/json" } : undefined,
    body: JSON.stringify(body),
  });
  if (response.status === 401) location.replace("/login?expired=1");
  if (!response.ok) {
    const reason = (await response.json().catch(() => null))?.detail;
    throw new Error(
      typeof reason === "string"
        ? reason
        : response.status === 429
          ? "Request limit reached. Try again later."
          : "Request failed. Please try again.",
    );
  }
  return response;
}
export function api(path: string, method: "DELETE"): Promise<void>;
export function api<T>(
  path: string,
  method?: string,
  body?: object,
): Promise<T>;
export async function api(
  path: string,
  method = "GET",
  body?: object,
): Promise<unknown> {
  const res = await request(path, method, body);
  return res.status === 204 ? undefined : res.json();
}
export async function* ask(
  question: string,
  conversation_id: string | null,
  document_ids: string[],
  request_id: string,
  signal: AbortSignal,
  regenerate_id?: string,
  graph = true,
  allow_groq = false,
) {
  const res = await request(
    "chat",
    "POST",
    {
      question,
      conversation_id,
      document_ids,
      request_id,
      regenerate_id,
      graph,
      allow_groq,
    },
    signal,
  );
  const reader = res.body!.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  try {
    while (true) {
      const { done, value } = await reader.read();
      if (done)
        throw new Error(
          "Connection interrupted. Retry to recover the response.",
        );
      buffer += value;
      let boundary;
      while ((boundary = buffer.indexOf("\n\n")) !== -1) {
        const frame = buffer.slice(0, boundary);
        buffer = buffer.slice(boundary + 2);
        const event: Event = JSON.parse(frame.slice(6));
        if (event.type === "error") throw new Error(event.detail);
        yield event;
        if (event.type === "done") return;
      }
    }
  } finally {
    reader.releaseLock();
  }
}
