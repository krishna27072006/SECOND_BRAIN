"use client";
import { useEffect, useRef, useState } from "react";
import { Brain, Plus, Sparkles, Pencil, Trash2 } from "lucide-react";
import Link from "next/link";
import { api } from "@/lib/chat";
import { Button } from "./ui/button";
const categories = ["Preference", "Learning goal", "Fact", "Project"];
type Draft = { content: string; category: string };
type Item = Draft & {
  id: string;
  origin: string;
  created_at: string;
  updated_at: string;
  version: number;
  conversation_id?: string;
};
type State = { enabled: boolean; items: Item[] };
const empty = { content: "", category: categories[0] };
export default function Memory() {
  const [state, set] = useState<State>(),
    [query, search] = useState(""),
    [filter, choose] = useState(""),
    [busy, wait] = useState(false),
    [error, fail] = useState(""),
    [draft, update] = useState<Draft>(empty),
    [item, pick] = useState<Item>(),
    [mode, show] = useState(""),
    [proposed, review] = useState(false);
  const dialog = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    let active = true;
    api<State>("memories")
      .then((s) => {
        if (active) set(s);
      })
      .catch((e) => {
        if (active) fail(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  function open(title: string, m?: Item) {
    pick(m);
    show(title);
    update(m ? { content: m.content, category: m.category } : empty);
    review(false);
    fail("");
    dialog.current?.showModal();
  }
  async function act(action: string) {
    if (!state || busy) return;
    wait(true);
    fail("");
    try {
      if (action === "toggle") {
        const { enabled } = await api<{ enabled: boolean }>(
          "memories/settings",
          "PUT",
          { enabled: !state.enabled },
        );
        set({ ...state, enabled });
        return;
      }
      if (action === "suggest") {
        update(await api<Draft>("memories/suggest", "POST", draft));
        review(true);
        return;
      }
      const rest = state.items.filter((m) => m.id !== item?.id);
      if (action === "Delete memory" && item) {
        await api("memories/" + item.id, "DELETE");
        set({ ...state, items: rest });
      } else {
        const saved = await api<Item>(
          item ? "memories/" + item.id : "memories",
          item ? "PUT" : "POST",
          { ...draft, version: item?.version, approved_suggestion: proposed },
        );
        set({ ...state, items: [saved, ...rest] });
        choose("");
        search("");
      }
      dialog.current?.close();
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  const visible = state?.items.filter(
    (m) =>
      (!filter || filter === m.category) &&
      m.content.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const options = categories.map((c) => <option key={c}>{c}</option>);
  return (
    <main className="mx-auto max-w-4xl p-5 sm:p-10 enter">
      <div className="flex flex-wrap justify-between items-center gap-4">
        <h1 className="text-3xl font-semibold tracking-tight">Memory</h1>
        <Button disabled={!state || busy} onClick={() => open("New memory")}>
          <Plus size={17} />
          New memory
        </Button>
      </div>
      <p className="mt-3 text-muted">
        Save preferences and personal context for future chats. Library sources
        remain the evidence for answers.
      </p>
      {error && !mode && (
        <p role="alert" className="text-danger mt-4">
          {error} <button onClick={() => location.reload()}>Reload</button>
        </p>
      )}
      {!state && !error && (
        <div
          role="status"
          aria-label="Loading memories"
          className="skeleton h-36 mt-6"
        />
      )}
      {state && (
        <>
          <section className="my-6 p-5 bg-panel border rounded-2xl flex gap-4 items-center">
            <Brain className="text-accent hidden sm:block" />
            <div className="flex-1">
              <h2 className="font-medium">Use memory in chat</h2>
              <p className="text-muted mt-1 text-sm">
                {state.enabled
                  ? "Relevant memories can be sent to Gemini with your question."
                  : "Paused. Saved memories stay here until you delete them."}
              </p>
            </div>
            <Button
              variant="outline"
              role="switch"
              aria-checked={state.enabled}
              aria-label="Use memory in chat"
              disabled={busy}
              onClick={() => act("toggle")}
            >
              {state.enabled ? "On" : "Off"}
            </Button>
          </section>
          <div className="flex flex-col sm:flex-row gap-2 mb-4">
            <input
              type="search"
              placeholder="Search memories"
              aria-label="Search memories"
              value={query}
              onChange={(e) => search(e.target.value)}
            />
            <select
              className="sm:max-w-48"
              aria-label="Filter memories"
              value={filter}
              onChange={(e) => choose(e.target.value)}
            >
              <option value="">All categories</option>
              {options}
            </select>
          </div>
          {visible?.length ? (
            visible.map((m) => (
              <article
                key={m.id}
                className="border-b py-5 flex gap-3 items-start"
              >
                <div className="min-w-0 flex-1">
                  <p className="text-accent font-medium text-xs">
                    {m.category}
                  </p>
                  <p className="my-2 text-base wrap-anywhere">{m.content}</p>
                  <p className="text-muted text-xs">
                    {m.origin} · {new Date(m.created_at).toLocaleString()}{" "}
                    {m.version > 1 &&
                      " · Edited " +
                        new Date(m.updated_at).toLocaleString()}{" "}
                    {m.conversation_id && (
                      <Link
                        href={"/chat?id=" + m.conversation_id}
                        className="underline"
                      >
                        Open chat
                      </Link>
                    )}
                  </p>
                </div>
                <button
                  className="icon-btn"
                  aria-label="Edit memory"
                  onClick={() => open("Edit memory", m)}
                >
                  <Pencil size={16} />
                </button>
                <button
                  className="icon-btn"
                  aria-label="Delete memory"
                  onClick={() => open("Delete memory", m)}
                >
                  <Trash2 size={16} />
                </button>
              </article>
            ))
          ) : (
            <div className="rounded-2xl border border-dashed p-10 text-center">
              <h2 className="text-lg font-semibold">
                {state.items.length
                  ? "No matching memories"
                  : "No memories yet"}
              </h2>
              <p className="mt-2 text-muted">
                {state.items.length
                  ? "Try another search or category."
                  : "Create one here or start a chat message with “Remember that…”"}
              </p>
            </div>
          )}
        </>
      )}
      <dialog
        ref={dialog}
        aria-labelledby="memory-title"
        onCancel={(e) => {
          if (busy) e.preventDefault();
        }}
        onClose={() => {
          show("");
          fail("");
        }}
      >
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void act(mode);
          }}
        >
          <h2 id="memory-title" className="text-xl font-semibold mb-4">
            {proposed ? "Review suggestion" : mode}
          </h2>
          {mode === "Delete memory" ? (
            <p className="wrap-anywhere">
              Remove “{draft.content}” from future chats? Existing chat messages
              will remain.
            </p>
          ) : (
            <>
              <label>
                Memory
                <textarea
                  required
                  minLength={2}
                  maxLength={400}
                  rows={4}
                  disabled={busy}
                  value={draft.content}
                  onChange={(e) =>
                    update({ ...draft, content: e.target.value })
                  }
                />
              </label>
              <label className="block mt-4">
                Category
                <select
                  disabled={busy}
                  value={draft.category}
                  onChange={(e) =>
                    update({ ...draft, category: e.target.value })
                  }
                >
                  {options}
                </select>
              </label>
              <p className="mt-3 text-xs text-muted">
                {proposed
                  ? "Nothing has been saved yet. Check the wording before approval."
                  : "Avoid sensitive details. Saving embeds this text. Suggest sends only this draft to Gemini for review."}
              </p>
              {!item && !proposed && (
                <Button
                  type="button"
                  className="mt-2"
                  variant="outline"
                  disabled={busy || draft.content.trim().length < 2}
                  onClick={() => act("suggest")}
                >
                  <Sparkles size={15} />
                  Suggest from draft
                </Button>
              )}
            </>
          )}
          {error && (
            <p role="alert" className="mt-4 text-danger">
              {error}
            </p>
          )}
          <div className="flex gap-2 justify-end mt-6">
            <Button
              type="button"
              variant="ghost"
              disabled={busy}
              onClick={() => dialog.current?.close()}
            >
              {proposed ? "Reject" : "Cancel"}
            </Button>
            <Button disabled={busy}>
              {busy
                ? "Working…"
                : proposed
                  ? "Approve memory"
                  : mode === "Delete memory"
                    ? "Delete"
                    : "Save memory"}
            </Button>
          </div>
        </form>
      </dialog>
    </main>
  );
}
