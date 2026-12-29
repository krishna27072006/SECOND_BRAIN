import { useState } from "react";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import highlight from "rehype-highlight";
import {
  ArrowUpRight,
  Check,
  Copy,
  FileText,
  Layers,
  NotebookPen,
} from "lucide-react";
import type { Source, Turn } from "@/lib/chat";

export function Response({
  turn,
  preview,
  follow,
  streaming = false,
}: {
  turn: Turn;
  preview: (s: Source) => void;
  follow?: (q: string) => void;
  streaming?: boolean;
}) {
  const [copy, setCopy] = useState("");
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(turn.content);
      setCopy("Copied");
    } catch {
      setCopy("Select the text to copy manually.");
    }
    setTimeout(() => setCopy(""), 2200);
  }
  return (
    <article className="enter min-w-0">
      <div className="flex items-center gap-2 font-semibold mb-3">
        <Layers size={18} className="text-accent" />
        SecondBrain
        {streaming && (
          <span
            role="status"
            className="text-accent animate-pulse font-normal text-xs"
          >
            Writing…
          </span>
        )}
      </div>
      <div className="answer text-[15px] leading-7 wrap-anywhere">
        <Markdown
          skipHtml
          remarkPlugins={[remarkGfm]}
          rehypePlugins={
            streaming ? [] : [[highlight, { ignoreMissing: true }]]
          }
          disallowedElements={["img", "a", "input"]}
          unwrapDisallowed
          components={{
            table: ({ children }) => (
              <div className="overflow-x-auto">
                <table>{children}</table>
              </div>
            ),
          }}
        >
          {turn.content}
        </Markdown>
      </div>
      {!streaming && (
        <>
          {turn.sources.length > 0 && (
            <div className="mt-5">
              <h2 className="eyebrow mb-2">Sources</h2>
              <div className="grid sm:grid-cols-2 gap-2">
                {turn.sources.map((source, i) => {
                  const Icon = source.page ? FileText : NotebookPen;
                  return (
                    <button
                      key={source.chunk_id}
                      onClick={() => preview(source)}
                      className="flex items-center gap-3 p-3 text-left border rounded-xl bg-panel hover:border-accent/60 hover:bg-raised min-w-0"
                    >
                      <Icon size={17} className="text-accent" />
                      <span className="min-w-0 flex-1">
                        <span className="block truncate font-medium">
                          {source.title}
                        </span>
                        <span className="text-xs text-muted">
                          {source.page
                            ? "PDF · Page " + source.page
                            : "Personal note"}
                        </span>
                      </span>
                      <span className="text-subtle text-xs">{i + 1}</span>
                      <ArrowUpRight size={15} className="text-muted" />
                    </button>
                  );
                })}
              </div>
            </div>
          )}
          <div className="flex items-center gap-1 mt-2">
            <button
              className="icon-btn -ml-2"
              title="Copy response"
              aria-label="Copy response"
              onClick={copyAnswer}
            >
              {copy === "Copied" ? <Check size={15} /> : <Copy size={15} />}
            </button>
            <span role="status" className="text-xs text-muted">
              {copy}
            </span>
          </div>
          {follow && turn.suggestions.length > 0 && (
            <div className="flex flex-wrap gap-2 mt-3">
              {turn.suggestions.map((q, i) => (
                <button
                  key={i}
                  onClick={() => follow(q)}
                  className="flex items-center gap-2 text-left text-[13px] text-muted border px-3 py-2 rounded-xl hover:text-ink hover:bg-raised wrap-anywhere"
                >
                  <ArrowUpRight size={14} className="text-accent" />
                  {q}
                </button>
              ))}
            </div>
          )}
        </>
      )}
    </article>
  );
}
