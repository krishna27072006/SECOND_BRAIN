"use client";
import { useEffect, useRef, useState } from "react";
import {
  Network,
  Cloud,
  ArrowUp,
  ArrowUpRight,
  BookOpen,
  History as Clock,
  Layers,
  LoaderCircle,
  MessageSquare,
  Pencil,
  Plus,
  Square,
  Trash2,
  X,
} from "lucide-react";
import { Button } from "../ui/button";
import {
  api,
  ask,
  type Source,
  type Thread,
  type Turn,
  type History,
} from "@/lib/chat";
import { documents, type Resource } from "@/lib/documents";
import { sourceLabel, Origin, names } from "../sources";
import { Response } from "./response";

const path = "conversations";
function problem(error: unknown) {
  if (error instanceof TypeError)
    return "Network connection interrupted. Please retry.";
  return error instanceof Error
    ? error.message
    : "Connection failed. Please try again.";
}
type Modal =
  | "History"
  | "Choose sources"
  | "Rename chat"
  | "Delete chat"
  | "Source preview";

export default function Chat() {
  const [threads, setThreads] = useState<Thread[]>([]);
  const [current, setCurrent] = useState<Thread | null>(null);
  const [turns, setTurns] = useState<Turn[]>([]);
  const [resources, setResources] = useState<Resource[]>([]);
  const [ids, setIds] = useState<string[]>([]);
  const [share, setShare] = useState(false);
  const [graph, setGraph] = useState(true);
  const [draft, setDraft] = useState("");
  const [replacing, setReplacing] = useState(false);
  const [pending, setPending] = useState("");
  const [status, setStatus] = useState("");
  const [partial, setPartial] = useState("");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modal, setModal] = useState<Modal>("History");
  const [source, setSource] = useState<Source>();
  const [context, setContext] = useState("");
  const [title, setTitle] = useState("");
  const [saving, setSaving] = useState(false);
  const [modalError, setModalError] = useState("");
  const dialog = useRef<HTMLDialogElement>(null);
  const controller = useRef<AbortController | null>(null);
  const scroll = useRef<HTMLDivElement>(null);
  const input = useRef<HTMLTextAreaElement>(null);
  const pinned = useRef(true);
  const attempt = useRef<{ key: string; id: string } | null>(null);
  const busy = loading || !!pending;
  const ready = resources.filter((r) => r.status === "completed");
  const scope =
    ids.length === 0
      ? "All sources"
      : ids.length === 1
        ? resources.find((r) => r.id === ids[0])?.title || "Unavailable source"
        : ids.length + " sources";
  function select(thread: Thread | null, messages: Turn[] = []) {
    attempt.current = null;
    setShare(false);
    setReplacing(false);
    setCurrent(thread);
    setTurns(messages);
    setDraft("");
    setError("");
    setIds(messages.at(-1)?.document_ids ?? []);
    pinned.current = true;
    window.history.replaceState(
      null,
      "",
      thread ? "/chat?id=" + thread.id : "/chat",
    );
  }
  useEffect(() => {
    let live = true;
    async function init() {
      const key = new URLSearchParams(location.search).get("id");
      try {
        const [items, docs] = await Promise.all([
          api<Thread[]>(path),
          documents<Resource[]>(),
        ]);
        if (!live) return;
        setThreads(items);
        setResources(docs);
        if (key) {
          const data = await api<History>(path + "/" + encodeURIComponent(key));
          if (live) select(data, data.messages);
        }
      } catch (e) {
        if (live) setError(problem(e));
      } finally {
        if (live) setLoading(false);
      }
    }
    void init();
    return () => {
      live = false;
      controller.current?.abort();
    };
  }, []);
  useEffect(() => {
    if (scroll.current && pinned.current)
      scroll.current.scrollTop = scroll.current.scrollHeight;
  }, [turns, partial, pending, loading]);
  async function open(key?: string) {
    dialog.current?.close();
    if (!key) {
      select(null);
      input.current?.focus();
      return;
    }
    setLoading(true);
    setError("");
    try {
      const data = await api<History>(path + "/" + key);
      select(data, data.messages);
    } catch (e) {
      setError(problem(e));
    } finally {
      setLoading(false);
    }
  }
  function show(kind: Modal) {
    setModalError("");
    setModal(kind);
    setTitle(current?.title ?? "");
    dialog.current?.showModal();
  }
  async function preview(s: Source) {
    setSource(s);
    setContext("");
    show("Source preview");
    const node = dialog.current!;
    const abort = new AbortController();
    node.addEventListener("close", () => abort.abort(), { once: true });
    try {
      const data = await api<{ content: string }>("sources/" + s.chunk_id);
      if (!abort.signal.aborted) setContext(data.content);
    } catch (e) {
      if (!abort.signal.aborted) setModalError(problem(e));
    }
  }
  async function change() {
    if (!current || saving) return;
    setSaving(true);
    try {
      const url = path + "/" + current.id;
      if (modal === "Delete chat") {
        await api(url, "DELETE");
        setThreads(threads.filter((t) => t.id !== current.id));
        select(null);
      } else {
        const updated = await api<Thread>(url, "PATCH", {
          title: title.trim(),
        });
        setThreads(threads.map((t) => (t.id === updated.id ? updated : t)));
        setCurrent(updated);
      }
      dialog.current?.close();
    } catch (e) {
      setModalError(problem(e));
    } finally {
      setSaving(false);
    }
  }
  async function send(value: string, regenerate?: Turn) {
    const selection = regenerate?.document_ids ?? ids;
    const question = value.trim();
    if (busy || !question || controller.current) return;
    const key = JSON.stringify([
      question,
      current?.id,
      [...selection].sort(),
      regenerate?.id,
      graph,
      share,
    ]);
    setShare(false);
    if (attempt.current?.key !== key)
      attempt.current = { key, id: crypto.randomUUID() };
    const abort = new AbortController();
    controller.current = abort;
    pinned.current = true;
    setReplacing(!!regenerate);
    setPending(question);
    if (!regenerate) setDraft("");
    setStatus("Searching your library");
    setError("");
    let content = "";
    try {
      for await (const event of ask(
        question,
        current?.id ?? null,
        selection,
        attempt.current.id,
        abort.signal,
        regenerate?.id,
        graph,
        share,
      )) {
        if (event.type === "status") setStatus(event.text);
        if (event.type === "delta") {
          content += event.text;
          setPartial(content);
        }
        if (event.type === "done") {
          attempt.current = null;
          const { thread, sources, suggestions } = event;
          setThreads([thread, ...threads.filter((t) => t.id !== thread.id)]);
          setTurns([
            ...(regenerate ? turns.slice(0, -2) : turns),
            {
              role: "user",
              content: question,
              sources: [],
              suggestions: [],
              document_ids: selection,
            },
            {
              role: "assistant",
              id: event.message_id,
              generated_by: event.generated_by,
              content,
              sources,
              suggestions,
              document_ids: selection,
            },
          ]);
          setCurrent(thread);
          window.history.replaceState(null, "", "/chat?id=" + thread.id);
        }
      }
    } catch (e) {
      if (regenerate) {
        setError(
          abort.signal.aborted
            ? "Stopped. Your previous answer is still shown."
            : problem(e),
        );
        return;
      }
      setDraft(question);
      setError(
        abort.signal.aborted
          ? "Stopped. Your question is ready to retry."
          : problem(e),
      );
    } finally {
      setPartial("");
      setPending("");
      controller.current = null;
      input.current?.focus();
    }
  }
  const history = (
    <div className="flex flex-col h-full gap-5">
      <Button
        disabled={busy}
        variant="outline"
        className="justify-start"
        onClick={() => open()}
      >
        <Plus size={16} />
        New chat
      </Button>
      <div className="min-h-0 overflow-y-auto">
        <h2 className="eyebrow mb-3 px-2">Recent chats</h2>
        {!threads.length && !loading && (
          <p className="text-muted px-2 text-[13px]">
            Your conversations will appear here.
          </p>
        )}
        {threads.map((t) => (
          <button
            key={t.id}
            disabled={busy}
            aria-current={t.id === current?.id}
            className="flex items-center gap-2 text-left w-full p-2.5 rounded-lg text-[13px] text-muted hover:bg-raised aria-current:bg-raised aria-current:text-ink"
            title={t.title}
            onClick={() => open(t.id)}
          >
            <MessageSquare size={14} />
            <span className="truncate">{t.title}</span>
          </button>
        ))}
      </div>
    </div>
  );
  const starters = ready.slice(0, 3);
  function questionBubble(text: string) {
    return (
      <div className="enter ml-auto max-w-[90%] sm:max-w-[80%] w-fit px-4 py-3 bg-raised rounded-2xl rounded-br-md whitespace-pre-wrap wrap-anywhere text-[15px] leading-6">
        {text}
      </div>
    );
  }
  return (
    <main className="enter flex h-[calc(100dvh-3.75rem)]">
      <aside
        className="hidden xl:block w-56 shrink-0 border-r bg-field p-4"
        aria-label="Chat history"
      >
        {history}
      </aside>
      <div className="min-w-0 flex flex-col flex-1">
        <div className="flex items-center gap-1 px-3 sm:px-6 py-2 border-b">
          <button
            className="icon-btn xl:hidden shrink-0"
            aria-label="Chat history"
            title="Chat history"
            onClick={() => show("History")}
          >
            <Clock size={17} />
          </button>
          <h1 className="text-sm font-medium truncate mr-auto">
            {current?.title || "New chat"}
          </h1>
          {current && (
            <>
              {(
                [
                  ["Rename chat", Pencil],
                  ["Delete chat", Trash2],
                ] as const
              ).map(([name, Icon]) => (
                <button
                  key={name}
                  className="icon-btn shrink-0"
                  disabled={busy}
                  title={name}
                  aria-label={name}
                  onClick={() => show(name)}
                >
                  <Icon size={16} />
                </button>
              ))}
            </>
          )}
          <button
            className="icon-btn xl:hidden shrink-0"
            aria-label="New chat"
            disabled={busy}
            onClick={() => open()}
          >
            <Plus size={19} />
          </button>
        </div>
        <div
          ref={scroll}
          onScroll={(e) => {
            const el = e.currentTarget;
            pinned.current =
              el.scrollHeight - el.scrollTop - el.clientHeight < 90;
          }}
          className="flex flex-col overflow-y-auto flex-1 min-h-0"
        >
          <div className="w-full max-w-3xl mx-auto px-4 sm:px-8 py-7 space-y-7 my-auto">
            {loading ? (
              <div
                role="status"
                aria-label="Loading conversation"
                className="space-y-3"
              >
                <div className="skeleton h-10 w-1/2 ml-auto" />
                <div className="skeleton h-5" />
                <div className="skeleton h-5 w-2/3" />
              </div>
            ) : (
              <>
                {!turns.length && !pending && (
                  <section className="enter max-w-lg mx-auto text-center">
                    <div className="mx-auto grid place-items-center size-14 bg-accent/10 text-accent rounded-2xl border border-accent/20">
                      <Layers size={28} />
                    </div>
                    <h2 className="mt-5 text-3xl tracking-tight font-semibold">
                      Ask your library
                    </h2>
                    <p className="text-muted mt-2 mb-7">
                      {ready.length
                        ? "Explore your library with answers linked to their sources."
                        : "Add a resource to start asking questions once it’s indexed."}
                    </p>
                    {starters.map((r) => (
                      <button
                        key={r.id}
                        className="flex gap-3 items-center text-left rounded-xl border p-3.5 w-full bg-panel mt-2 hover:bg-raised hover:border-edge"
                        onClick={() => {
                          setIds([r.id]);
                          setDraft(
                            "What are the key points in this " +
                              (r.source_type === "youtube"
                                ? "video transcript"
                                : names[r.source_type]) +
                              "?",
                          );
                          input.current?.focus();
                        }}
                      >
                        <BookOpen size={16} className="text-accent" />
                        <span className="truncate flex-1">
                          Explore {r.title}
                        </span>
                        <ArrowUpRight size={16} className="text-muted" />
                      </button>
                    ))}
                    {!ready.length && (
                      <a className="text-accent" href="/library">
                        Open Knowledge Library →
                      </a>
                    )}
                  </section>
                )}
                {(replacing && pending ? turns.slice(0, -2) : turns).map(
                  (turn, i) =>
                    turn.role === "user" ? (
                      <div key={i}>{questionBubble(turn.content)}</div>
                    ) : (
                      <Response
                        key={current?.id + "-" + i}
                        turn={turn}
                        preview={preview}
                        regenerate={
                          turn.id &&
                          !/^(please\s+)?remember\s+that\s/i.test(
                            turns[i - 1]?.content ?? "",
                          ) &&
                          i === turns.length - 1 &&
                          !busy
                            ? () => send(turns[i - 1].content, turn)
                            : undefined
                        }
                        follow={
                          i === turns.length - 1 && !busy
                            ? (q) => {
                                setDraft(q);
                                input.current?.focus();
                              }
                            : undefined
                        }
                      />
                    ),
                )}
                {pending && (
                  <>
                    {questionBubble(pending)}
                    {partial ? (
                      <Response
                        streaming
                        turn={{
                          role: "assistant",
                          content: partial,
                          sources: [],
                          suggestions: [],
                          document_ids: ids,
                        }}
                        preview={preview}
                      />
                    ) : (
                      <div
                        role="status"
                        className="flex gap-2 items-center text-muted"
                      >
                        <LoaderCircle
                          size={17}
                          className="animate-spin text-accent"
                        />
                        {status}…
                      </div>
                    )}
                  </>
                )}
              </>
            )}
          </div>
        </div>
        <div className="w-full max-w-3xl mx-auto px-4 sm:px-8 pt-2 pb-3 sm:pb-5">
          {error && (
            <p role="alert" className="text-danger mb-3">
              {error}{" "}
              {replacing && turns.length >= 2 ? (
                <button
                  className="font-semibold underline text-ink"
                  disabled={busy}
                  onClick={() =>
                    send(turns[turns.length - 2].content, turns.at(-1))
                  }
                >
                  Retry
                </button>
              ) : draft.trim() ? (
                <button
                  className="font-semibold underline text-ink"
                  disabled={busy}
                  onClick={() => send(draft)}
                >
                  Retry
                </button>
              ) : (
                <button className="underline" onClick={() => location.reload()}>
                  Reload
                </button>
              )}
            </p>
          )}
          <form
            className="rounded-2xl border border-edge focus-within:border-accent/70 transition-colors bg-panel p-3 shadow-lg"
            onSubmit={(e) => {
              e.preventDefault();
              void send(draft);
            }}
          >
            <textarea
              aria-label="Message"
              className="m-0 border-none bg-transparent focus:shadow-none pt-1 px-1 resize-none [field-sizing:content] max-h-[25dvh] min-h-10"
              ref={input}
              rows={1}
              placeholder="Ask a question about your library…"
              maxLength={1800}
              value={draft}
              readOnly={!!pending}
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => {
                if (
                  e.key === "Enter" &&
                  !e.shiftKey &&
                  !e.nativeEvent.isComposing
                ) {
                  e.preventDefault();
                  void send(draft);
                }
              }}
            />
            <div className="flex items-center gap-2">
              <button
                type="button"
                disabled={busy}
                aria-label={"Choose sources, " + scope}
                onClick={() => show("Choose sources")}
                className="inline-flex min-w-0 items-center gap-2 rounded-lg border px-3 h-9 text-[13px] text-muted hover:bg-raised"
              >
                <BookOpen size={15} className="text-accent" />
                <span className="truncate">{scope}</span>
              </button>
              <button
                type="button"
                aria-pressed={graph}
                aria-label="Graph-enhanced retrieval"
                title={
                  graph
                    ? "Use relevant graph evidence when available"
                    : "Graph retrieval off"
                }
                disabled={busy}
                onClick={() => setGraph(!graph)}
                className={
                  "inline-flex shrink-0 gap-1.5 items-center px-2 h-9 border rounded-lg text-xs " +
                  (graph
                    ? "bg-accent/10 border-accent/30 text-accent"
                    : "text-muted hover:bg-raised")
                }
              >
                <Network size={15} />
                <span className="hidden sm:inline">Graph</span>
              </button>
              <button
                type="button"
                disabled={busy}
                aria-pressed={share}
                aria-label="Allow Groq for next message"
                title="Allow Groq for next message"
                className={
                  "inline-flex shrink-0 items-center gap-1 border rounded-lg h-9 px-2 text-xs " +
                  (share
                    ? "bg-accent/10 text-accent"
                    : "text-muted hover:bg-raised")
                }
                onClick={() =>
                  setShare(
                    !share &&
                      window.confirm(
                        "Allow Groq for this send only? Your question, recent conversation and retrieved library excerpts may be sent to Groq. Saved memory context stays with Gemini. Gemini remains the default and fallback.",
                      ),
                  )
                }
              >
                <Cloud size={15} />
                <span className="hidden sm:inline">Groq</span>
              </button>
              {ids.length > 0 && (
                <button
                  type="button"
                  disabled={busy}
                  aria-label="Clear filter"
                  className="icon-btn shrink-0"
                  onClick={() => setIds([])}
                >
                  <X size={15} />
                </button>
              )}
              {pending ? (
                <button
                  type="button"
                  className="icon-btn ml-auto bg-raised shrink-0"
                  aria-label="Stop response"
                  onClick={() => controller.current?.abort()}
                >
                  <Square size={14} fill="currentColor" />
                </button>
              ) : (
                <Button
                  className="size-9 rounded-full p-0 ml-auto shrink-0"
                  disabled={busy || !draft.trim()}
                  aria-label="Send message"
                >
                  <ArrowUp size={20} />
                </Button>
              )}
            </div>
          </form>
          <p className="text-center text-[11px] mt-2 text-subtle">
            Gemini receives recent chat, excerpts and relevant enabled memories.
            Use “Remember that…” to save.
          </p>
        </div>
      </div>
      <dialog ref={dialog} aria-label={modal} className="max-h-[85dvh]">
        <div className="flex items-center justify-between mb-4">
          <h2 className="text-lg font-semibold">{modal}</h2>
          <button
            className="icon-btn"
            aria-label="Close"
            onClick={() => dialog.current?.close()}
          >
            <X size={17} />
          </button>
        </div>
        {modal === "History" && history}
        {modal === "Source preview" && source && (
          <div className="wrap-anywhere">
            <h3 className="font-semibold">{source.title}</h3>
            <p className="text-muted text-xs mt-1">{sourceLabel(source)}</p>
            <Origin url={source.source_url} seconds={source.seconds} />
            <blockquote className="my-4 pl-3 border-l-2 border-accent leading-6">
              {source.quote}
            </blockquote>
            {context ? (
              <>
                <h3 className="eyebrow mb-2">Full passage</h3>
                <p className="text-muted leading-6 whitespace-pre-wrap">
                  {context}
                </p>
              </>
            ) : (
              !modalError && <div className="skeleton h-16" />
            )}
          </div>
        )}
        {modal === "Choose sources" && (
          <>
            <p className="text-muted mb-3">
              Select up to 20 indexed resources. Leave all unchecked to search
              your entire library.
            </p>
            <div className="max-h-[45dvh] overflow-y-auto">
              {ready.map((r) => (
                <label
                  key={r.id}
                  className="flex items-center gap-3 p-2 rounded-lg hover:bg-raised wrap-anywhere"
                >
                  <input
                    type="checkbox"
                    className="mt-0 size-4 shrink-0 accent-action"
                    checked={ids.includes(r.id)}
                    disabled={ids.length >= 20 && !ids.includes(r.id)}
                    onChange={(e) =>
                      setIds(
                        e.target.checked
                          ? [...ids, r.id]
                          : ids.filter((id) => id !== r.id),
                      )
                    }
                  />
                  {r.title}
                </label>
              ))}
            </div>
            <div className="flex justify-between mt-4">
              <Button variant="ghost" onClick={() => setIds([])}>
                Clear filter
              </Button>
              <Button onClick={() => dialog.current?.close()}>Done</Button>
            </div>
          </>
        )}
        {(modal === "Rename chat" || modal === "Delete chat") && (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void change();
            }}
          >
            {modal === "Rename chat" ? (
              <label>
                Chat title
                <input
                  value={title}
                  maxLength={200}
                  required
                  onChange={(e) => setTitle(e.target.value)}
                />
              </label>
            ) : (
              <p>
                This will permanently delete the conversation and its messages.
              </p>
            )}
            <Button className="w-full mt-5" disabled={saving || !title.trim()}>
              {modal === "Rename chat" ? "Save changes" : "Delete conversation"}
            </Button>
          </form>
        )}
        {modalError && (
          <p role="alert" className="text-danger mt-3">
            {modalError}
          </p>
        )}
      </dialog>
    </main>
  );
}
