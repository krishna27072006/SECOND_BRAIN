import { useState, useDeferredValue } from "react";
import { icons, sourceLabel } from "../sources";
import type { Root, Element, ElementContent } from "hast";
import remarkMath from "remark-math";
import katex from "rehype-katex";
import "katex/dist/katex.min.css";
import Markdown from "react-markdown";
import remarkGfm from "remark-gfm";
import highlight from "rehype-highlight";
import {
  ArrowUpRight,
  Check,
  Copy,
  Layers,
  RotateCcw,
  ChevronDown,
} from "lucide-react";
import type { Source, Turn } from "@/lib/chat";

// Only server-numbered text becomes a control. Leave literal examples in code alone.
function references() {
  function walk(node: Root | Element) {
    for (const child of node.children) {
      if (
        child.type === "element" &&
        !["code", "pre", "a"].includes(child.tagName)
      )
        walk(child);
    }
    if (node.type === "element") {
      node.children = node.children.flatMap<ElementContent>((child) =>
        child.type !== "text"
          ? [child]
          : child.value
              .split(/(\[\[\d+\]\](?:[ \t]*\[\[\d+\]\])*)/)
              .filter(Boolean)
              .map((value) =>
                /^\[\[\d+\]\]/.test(value)
                  ? {
                      type: "element",
                      tagName: "sup",
                      properties: {},
                      children: [
                        { type: "text", value: value.match(/\d+/g)!.join(",") },
                      ],
                    }
                  : { type: "text", value },
              ),
      );
    }
  }
  return walk;
}

function SourceGroup({
  items,
  preview,
}: {
  items: { source: Source; index: number }[];
  preview: (s: Source) => void;
}) {
  const [expanded, setExpanded] = useState(false);
  const source = items[0].source;
  const Icon = icons[source.source_type ?? (source.page ? "pdf" : "note")];
  const multiple = items.length > 1;
  return (
    <div className="rounded-xl border bg-panel min-w-0 self-start overflow-hidden">
      <div className="flex items-center">
        <button
          className="flex items-center text-left gap-2.5 min-w-0 flex-1 px-3 py-2 hover:bg-raised"
          onClick={() => preview(source)}
        >
          <Icon className="text-accent shrink-0" size={16} />
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium">{source.title}</span>
            <span className="text-xs text-muted">
              {sourceLabel(source)} · {items.length}{" "}
              {multiple ? "passages" : "passage"}
            </span>
          </span>
          {multiple ? null : <ArrowUpRight size={14} className="text-muted" />}
        </button>
        {multiple && (
          <button
            aria-expanded={expanded}
            aria-label={"Supporting passages for " + source.title}
            className="icon-btn mr-1"
            onClick={() => setExpanded(!expanded)}
          >
            <ChevronDown size={16} className={expanded ? "rotate-180" : ""} />
          </button>
        )}
      </div>
      {expanded && (
        <div className="enter">
          {items.map(({ source: s, index }) => (
            <button
              key={index}
              className="block border-t w-full text-left px-3 py-2 hover:bg-raised text-xs leading-5"
              onClick={() => preview(s)}
            >
              <span className="text-accent">
                [{index}] {sourceLabel(s)}
              </span>
              <span className="block text-muted line-clamp-2 wrap-anywhere">
                {s.quote}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export function Response({
  turn,
  preview,
  follow,
  regenerate,
  streaming = false,
}: {
  turn: Turn;
  preview: (s: Source) => void;
  regenerate?: () => void;
  follow?: (q: string) => void;
  streaming?: boolean;
}) {
  const [copy, setCopy] = useState("");
  const deferred = useDeferredValue(turn.content);
  const groups = new Map<string, { source: Source; index: number }[]>();
  turn.sources.forEach((source, i) => {
    const key = source.document_id;
    if (!groups.has(key)) groups.set(key, []);
    groups.get(key)!.push({ source, index: i + 1 });
  });
  async function copyAnswer() {
    try {
      await navigator.clipboard.writeText(
        turn.content.replace(/\[\[(\d+)\]\]/g, "[$1]"),
      );
      setCopy("Copied");
    } catch {
      setCopy("Select the text to copy manually.");
    }
    setTimeout(() => setCopy(""), 2200);
  }
  return (
    <article className="min-w-0">
      <div className="flex flex-wrap items-center gap-2 font-semibold mb-3">
        <Layers size={18} className="text-accent" />
        SecondBrain
        {turn.generated_by && (
          <span className="text-xs text-muted font-normal [overflow-wrap:anywhere]">
            {turn.generated_by}
          </span>
        )}
        {turn.sources.some((s) => s.graph_added) && (
          <span className="text-xs font-normal text-accent">
            Knowledge graph enhanced
          </span>
        )}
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
          remarkPlugins={[remarkGfm, remarkMath]}
          rehypePlugins={[
            references,
            [katex, { trust: false, maxSize: 12, maxExpand: 500 }],
            [highlight, { ignoreMissing: true }],
          ]}
          disallowedElements={["img", "a", "input"]}
          unwrapDisallowed
          components={{
            sup: ({ children }) => {
              const refs = String(children).split(",").map(Number);
              return (
                <sup className="inline-flex align-middle gap-px rounded-md bg-accent/10 whitespace-nowrap">
                  {refs.map((n) => {
                    const source = turn.sources[n - 1];
                    if (!source && !streaming) return null;
                    return (
                      <button
                        key={n}
                        type="button"
                        className="inline-flex items-center justify-center min-w-[18px] h-5 px-0.5 rounded leading-none text-[11px] font-medium text-accent hover:bg-accent/20 pointer-coarse:min-w-6 pointer-coarse:h-6"
                        aria-label={"Citation " + n}
                        title={source?.title}
                        disabled={!source}
                        onClick={() => preview(source)}
                      >
                        {n}
                      </button>
                    );
                  })}
                </sup>
              );
            },
            table: ({ children }) => (
              <div
                tabIndex={0}
                role="region"
                aria-label="Response table"
                className="overflow-x-auto"
              >
                <table>{children}</table>
              </div>
            ),
          }}
        >
          {streaming ? deferred : turn.content}
        </Markdown>
      </div>
      {!streaming && (
        <>
          {turn.sources.length > 0 && (
            <div className="mt-5">
              <h2 className="eyebrow mb-2">Sources</h2>
              <div className="grid sm:grid-cols-2 gap-2">
                {[...groups].map(([key, items]) => (
                  <SourceGroup key={key} items={items} preview={preview} />
                ))}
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
            {regenerate && (
              <button
                className="icon-btn"
                aria-label="Regenerate response"
                title="Regenerate response"
                onClick={regenerate}
              >
                <RotateCcw size={15} />
              </button>
            )}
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
