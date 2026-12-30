import { useState, useEffect } from "react";
import { Sparkles, ChevronRight, LoaderCircle } from "lucide-react";
import { documents, type Detail, type Resource } from "@/lib/documents";
import { icons, Origin, sourceLabel } from "./sources";
import { Button } from "./ui/button";

export function ResourceInsights({
  detail,
  onSelect,
}: {
  detail: Detail;
  onSelect: (id: string) => void;
}) {
  const [summary, setSummary] = useState(detail.summary);
  const [pending, setPending] = useState(false);
  const [problem, setProblem] = useState("");
  const [related, setRelated] = useState<Resource[]>([]);
  const [failed, setFailed] = useState(false);
  const path = "/" + detail.id;
  useEffect(() => {
    let active = true;
    documents<Resource[]>(path + "/related")
      .then((rows) => {
        if (active) setRelated(rows);
      })
      .catch(() => {
        if (active) setFailed(true);
      });
    return () => {
      active = false;
    };
  }, [path]);
  async function generate() {
    setPending(true);
    setProblem("");
    try {
      setSummary(
        (await documents(path + "/summary", "POST")) as Detail["summary"],
      );
    } catch (e) {
      setProblem(
        e instanceof Error ? e.message : "Summary unavailable. Please retry.",
      );
    } finally {
      setPending(false);
    }
  }
  return (
    <div className="my-5 space-y-4">
      {summary ? (
        <section className="enter rounded-xl bg-accent/5 border border-accent/20 p-4">
          <h3 className="flex gap-2 items-center text-accent font-medium mb-3">
            <Sparkles size={16} />
            AI-generated summary
          </h3>
          <p className="whitespace-pre-wrap wrap-anywhere leading-6">
            {summary.text}
          </p>
          <details className="mt-3">
            <summary className="text-ink cursor-pointer">
              Supporting excerpts ({summary.sources.length})
            </summary>
            {summary.sources.map((source) => (
              <blockquote
                key={source.chunk_id}
                className="wrap-anywhere mt-3 pl-3 border-l border-accent text-[13px] leading-5"
              >
                <span className="block text-muted mb-1">
                  {sourceLabel(source)}
                </span>
                {source.quote}
                <div>
                  <Origin url={source.source_url} seconds={source.seconds} />
                </div>
              </blockquote>
            ))}
          </details>
        </section>
      ) : (
        <div className="flex items-center flex-wrap gap-2">
          <Button variant="outline" onClick={generate} disabled={pending}>
            {pending ? (
              <LoaderCircle size={16} className="animate-spin" />
            ) : (
              <Sparkles size={16} className="text-accent" />
            )}
            <span aria-live="polite">
              {pending
                ? "Generating summary…"
                : problem
                  ? "Retry summary"
                  : "Generate summary"}
            </span>
          </Button>
          <span className="text-xs text-muted">Sends excerpts to Gemini</span>
        </div>
      )}
      {problem && (
        <p role="alert" className="text-danger">
          {problem}
        </p>
      )}
      {failed && (
        <p className="text-muted text-xs">
          Related resources are temporarily unavailable.
        </p>
      )}
      {related.length > 0 && (
        <section className="enter">
          <h3 className="eyebrow mb-2">Related resources</h3>
          {related.map((r) => {
            const Icon = icons[r.source_type];
            return (
              <button
                key={r.id}
                className="flex gap-2 items-center w-full rounded-lg text-left hover:bg-raised py-2.5 px-2"
                onClick={() => onSelect(r.id)}
              >
                <Icon size={15} className="text-muted" />
                <span className="flex-1 truncate">{r.title}</span>
                <ChevronRight size={15} />
              </button>
            );
          })}
        </section>
      )}
    </div>
  );
}
