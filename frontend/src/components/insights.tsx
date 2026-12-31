"use client";
import { useEffect, useRef, useState } from "react";
import {
  ArrowUpRight,
  Check,
  Lightbulb,
  LoaderCircle,
  Sparkles,
} from "lucide-react";
import { documents, type Resource } from "@/lib/documents";
import { api, type Source } from "@/lib/chat";
import { icons, sourceLabel, Origin } from "./sources";
import { Button } from "./ui/button";
type Finding = { kind: string; text: string; sources: Source[] };
type Difference = {
  classification: string;
  explanation: string;
  context: string;
  claims: { text: string; source: Source }[];
};
type Report = {
  conflicts?: Difference[];
  id: string;
  created_at: string;
  document_ids: string[];
  findings: Finding[];
  cached: boolean;
};
export default function Insights() {
  const [resources, set] = useState<Resource[]>(),
    [ids, select] = useState<string[]>([]),
    [history, record] = useState<Report[]>([]),
    [report, view] = useState<Report>(),
    [error, fail] = useState(""),
    [busy, wait] = useState(false),
    [filter, search] = useState(""),
    [source, inspect] = useState<Source>(),
    [full, context] = useState(""),
    [message, status] = useState("");
  const dialog = useRef<HTMLDialogElement>(null),
    request = useRef(0);
  useEffect(() => {
    let active = true;
    Promise.all([documents<Resource[]>(), api<Report[]>("insights")])
      .then(([docs, saved]) => {
        if (active) {
          set(docs.filter((d) => d.status === "completed"));
          record(saved);
        }
      })
      .catch((e) => {
        if (active) fail(e.message);
      });
    return () => {
      active = false;
    };
  }, []);
  function open(r: Report) {
    select(r.document_ids);
    view(r);
    fail("");
    status("Saved report");
  }
  async function generate() {
    wait(true);
    fail("");
    status("");
    try {
      const result = await api<Report>("insights", "POST", {
        document_ids: ids,
      });
      view(result);
      record(
        [result, ...history.filter((h) => h.id !== result.id)].slice(0, 12),
      );
      status(result.cached ? "Reused saved report" : "Generated just now");
    } catch (e) {
      fail((e as Error).message);
    } finally {
      wait(false);
    }
  }
  async function preview(s: Source) {
    const current = ++request.current;
    inspect(s);
    context("");
    dialog.current?.showModal();
    try {
      const p = await api<{ content: string }>("sources/" + s.chunk_id);
      if (current === request.current) context(p.content);
    } catch {
      if (current === request.current)
        context("Source unavailable. Refresh your reports.");
    }
  }
  function citation(s: Source) {
    return (
      <button
        key={s.chunk_id + s.quote}
        className="flex items-center gap-2 text-left min-w-0 max-w-full text-xs px-3 py-2 rounded-lg border bg-canvas hover:border-accent text-accent"
        onClick={() => preview(s)}
      >
        <span className="truncate">{s.title}</span>
        <span className="shrink-0">{sourceLabel(s)}</span>
        <ArrowUpRight size={13} />
      </button>
    );
  }
  return (
    <main className="mx-auto max-w-6xl p-5 sm:p-9 enter">
      <h1 className="font-semibold text-3xl tracking-tight">Insights</h1>
      <p className="text-muted mt-2 mb-7">
        Compare two to six indexed resources. Gemini receives sampled passages
        only when you generate a report.
      </p>
      {error && (
        <p role="alert" className="mb-4 text-danger">
          {error}
        </p>
      )}
      {!resources && !error && (
        <div
          role="status"
          aria-label="Loading library"
          className="skeleton h-64"
        />
      )}
      {resources && (
        <div className="grid lg:grid-cols-[310px_minmax(0,1fr)] gap-6">
          <aside className="min-w-0">
            <section className="bg-panel p-4 border rounded-2xl">
              <div className="flex justify-between items-center">
                <h2 className="font-semibold">Resources</h2>
                <span className="text-xs text-muted">
                  {ids.length} / 6 selected
                </span>
              </div>
              <input
                type="search"
                aria-label="Find a resource"
                placeholder="Find a resource"
                value={filter}
                onChange={(e) => search(e.target.value)}
              />
              <div className="max-h-64 lg:max-h-96 overflow-auto my-3">
                {!resources.length && (
                  <p className="text-muted py-4">
                    Add a resource in the library to get started.
                  </p>
                )}
                {resources
                  .filter((d) =>
                    d.title.toLowerCase().includes(filter.trim().toLowerCase()),
                  )
                  .map((d) => {
                    const Icon = icons[d.source_type],
                      checked = ids.includes(d.id);
                    return (
                      <button
                        key={d.id}
                        disabled={busy || (!checked && ids.length >= 6)}
                        aria-pressed={checked}
                        className={
                          "w-full flex gap-2 text-left items-center rounded-lg py-3 px-2 hover:bg-raised disabled:opacity-60 " +
                          (checked ? "bg-accent/10 text-accent" : "")
                        }
                        onClick={() => {
                          view(undefined);
                          fail("");
                          select(
                            checked
                              ? ids.filter((id) => id !== d.id)
                              : [...ids, d.id],
                          );
                        }}
                      >
                        <Icon size={16} />
                        <span className="wrap-anywhere">{d.title}</span>
                        {checked && <Check className="ml-auto" size={15} />}
                      </button>
                    );
                  })}
              </div>
              <Button
                className="w-full"
                disabled={busy || ids.length < 2}
                onClick={generate}
              >
                {busy ? (
                  <LoaderCircle size={16} className="animate-spin" />
                ) : (
                  <Sparkles size={16} />
                )}
                {busy ? "Comparing…" : "Generate insights"}
              </Button>
            </section>
            <h2 className="mt-6 mb-2 eyebrow">Recent reports</h2>
            {!history.length && (
              <p className="text-muted text-sm">
                Your saved reports will appear here.
              </p>
            )}
            {history.map((r) => (
              <button
                key={r.id}
                disabled={busy}
                className="block text-left p-3 rounded-xl hover:bg-panel w-full"
                onClick={() => open(r)}
              >
                <span className="block truncate font-medium">
                  {r.document_ids
                    .map((id) => resources.find((d) => d.id === id)?.title)
                    .join(" · ")}
                </span>
                <span className="text-xs text-muted">
                  {new Date(r.created_at).toLocaleString()}
                </span>
              </button>
            ))}
          </aside>
          <section aria-label="Report" className="min-w-0">
            {busy ? (
              <div
                role="status"
                className="skeleton h-64"
                aria-label="Comparing resources"
              />
            ) : report ? (
              <div className="enter">
                <div className="text-muted text-xs mb-4" role="status">
                  {message} · {report.document_ids.length} sources selected
                </div>
                <h2 className="text-xl font-semibold">Knowledge synthesis</h2>
                <p className="text-muted text-sm mt-1">
                  AI interpretations of sampled evidence. Open each citation to
                  verify the wording.
                </p>
                {report.findings.map((f, i) => (
                  <article key={i} className="py-5 border-b">
                    <h3 className="text-accent font-medium">
                      {f.kind === "Question"
                        ? "Suggested question"
                        : f.kind === "Gap"
                          ? "Possible gap"
                          : f.kind}
                    </h3>
                    <p className="my-3 leading-7 wrap-anywhere">{f.text}</p>
                    <div className="flex flex-wrap gap-2">
                      {f.sources.map(citation)}
                    </div>
                  </article>
                ))}
                <h2 className="text-xl font-semibold mt-7">
                  Claims to compare
                </h2>
                {!report.conflicts?.length && (
                  <p className="mt-2 text-muted">
                    No supported disagreement found in the sampled passages.
                  </p>
                )}
                {report.conflicts?.map((c, i) => (
                  <article
                    key={i}
                    className="bg-panel border rounded-2xl p-4 mt-4"
                  >
                    <h3 className="font-medium text-accent">
                      {c.classification}
                    </h3>
                    <div className="grid sm:grid-cols-2 gap-4 my-4">
                      {c.claims.map(({ text, source }, j) => (
                        <section key={j} className="min-w-0">
                          <h4 className="text-muted text-xs font-medium">
                            Claim {j ? "B" : "A"}
                          </h4>
                          <blockquote className="my-3 wrap-anywhere">
                            “{text}”
                          </blockquote>
                          {citation(source)}
                        </section>
                      ))}
                    </div>
                    <p className="leading-6 wrap-anywhere">{c.explanation}</p>
                    <h4 className="eyebrow mt-4">Context</h4>
                    <p className="mt-1 text-muted wrap-anywhere">{c.context}</p>
                  </article>
                ))}
              </div>
            ) : (
              <div className="text-center py-16 border border-dashed rounded-2xl text-muted">
                <Lightbulb className="mx-auto mb-4 text-accent" />
                <h2 className="text-lg text-ink font-medium">
                  Explore connections
                </h2>
                <p className="mt-2 px-4">
                  Select resources or open a saved report to review themes,
                  evidence and gaps.
                </p>
              </div>
            )}
          </section>
        </div>
      )}
      <dialog
        ref={dialog}
        aria-label="Source evidence"
        className="max-h-[85dvh] overflow-auto sm:w-[560px]"
      >
        {source && (
          <>
            <h2 className="text-lg font-semibold wrap-anywhere">
              {source.title}
            </h2>
            <p className="text-muted">{sourceLabel(source)}</p>
            <Origin url={source.source_url} seconds={source.seconds} />
            <blockquote className="my-4 border-l-2 border-accent pl-4 wrap-anywhere">
              {source.quote}
            </blockquote>
            <h3 className="eyebrow">Full passage</h3>
            <p className="my-3 text-muted whitespace-pre-wrap wrap-anywhere">
              {full || "Loading…"}
            </p>
          </>
        )}
        <Button onClick={() => dialog.current?.close()}>Done</Button>
      </dialog>
    </main>
  );
}
