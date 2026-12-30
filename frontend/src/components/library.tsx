"use client";
import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";
import {
  BookOpen,
  NotebookPen,
  Search,
  ArrowUpRight,
  ChevronRight,
  LoaderCircle,
  Check,
  CheckCircle2,
  ArrowDownWideNarrow,
  ChevronDown,
  X,
  Plus,
  FolderSearch,
} from "lucide-react";
import {
  documents,
  processing,
  type Resource,
  type Config,
} from "@/lib/documents";
import { Button } from "./ui/button";
import { Paper } from "./library-art";
import { icons, names } from "./sources";
import ResourceDialog from "./resource-dialog";

function Status({ item }: { item: Resource }) {
  return (
    <span
      className={
        "flex items-center gap-1.5 text-xs capitalize " +
        (item.status === "failed"
          ? "text-danger"
          : processing(item)
            ? "text-warning"
            : "text-success")
      }
    >
      {processing(item) ? (
        <LoaderCircle size={14} className="animate-spin" />
      ) : item.status === "completed" ? (
        <CheckCircle2 size={14} />
      ) : (
        <span className="size-1.5 rounded-full bg-current" />
      )}
      {item.status}
    </span>
  );
}

const sorts = ["Newest first", "Oldest first", "Title A–Z"];
function Sort({ sort, choose }: { sort: number; choose: (n: number) => void }) {
  const trigger = useRef<HTMLButtonElement>(null);
  const [open, setOpen] = useState(false);
  return (
    <div
      className="relative"
      onBlur={(e) => {
        if (!e.currentTarget.contains(e.relatedTarget)) setOpen(false);
      }}
      onKeyDown={(e) => {
        if (e.key === "Escape") {
          setOpen(false);
          trigger.current?.focus();
        }
      }}
    >
      <button
        ref={trigger}
        aria-expanded={open}
        className="flex items-center gap-1.5 h-10 px-2 sm:px-3 rounded-lg border text-[13px] text-muted hover:text-ink bg-panel hover:bg-raised"
        onClick={() => setOpen(!open)}
      >
        <ArrowDownWideNarrow size={15} />
        {sorts[sort]}
        <ChevronDown size={14} />
      </button>
      {open && (
        <div className="enter absolute z-10 right-0 top-11 rounded-xl border border-edge bg-panel shadow-xl p-1.5 w-44">
          {sorts.map((label, i) => (
            <button
              key={label}
              aria-pressed={sort === i}
              className="flex w-full items-center justify-between px-3 py-2 hover:bg-raised rounded-md text-[13px]"
              onClick={() => {
                choose(i);
                setOpen(false);
                trigger.current?.focus();
              }}
            >
              {label}
              {sort === i && <Check size={15} className="text-accent" />}
            </button>
          ))}
        </div>
      )}
    </div>
  );
}

export default function Library({ compact = false }: { compact?: boolean }) {
  const params = useSearchParams();
  const [items, setItems] = useState<Resource[] | null>(null);
  const [config, setConfig] = useState<Config>();
  const [query, setQuery] = useState("");
  const kind =
    !compact &&
    ["pdf", "note", "website", "youtube"].includes(params.get("type") ?? "")
      ? params.get("type")
      : "all";
  const [selection, setSelection] = useState<string | null>(
    !compact && params.has("add") ? "new" : null,
  );
  const [error, setError] = useState("");
  const [revision, refresh] = useState(0);
  const [sort, choose] = useState(0);
  const [notice, notify] = useState("");
  const reduce = useReducedMotion();
  const search = useRef<HTMLInputElement>(null);
  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => notify(""), 3100);
    return () => clearTimeout(timer);
  }, [notice]);
  useEffect(() => {
    if (compact) return;
    const params = new URLSearchParams(location.search);
    if (params.has("search")) search.current?.focus();
    if (params.has("add") || params.has("search"))
      history.replaceState(null, "", "/library");
  }, [compact]);
  useEffect(() => {
    let active = true;
    let timer: ReturnType<typeof setTimeout>;
    async function load() {
      try {
        const [list, options] = await Promise.all([
          documents<Resource[]>(),
          documents<Config>("/config"),
        ]);
        if (!active) return;
        setItems(list);
        setConfig(options);
        setError("");
        if (list.some(processing)) timer = setTimeout(load, 1600);
      } catch {
        if (active) setError("Could not load the library.");
      }
    }
    void load();
    return () => {
      active = false;
      clearTimeout(timer);
    };
  }, [revision]);

  const visible = (items ?? []).filter(
    (item) =>
      (kind === "all" || item.source_type === kind) &&
      [item.title, item.source_url, ...item.tags]
        .join(" ")
        .toLowerCase()
        .includes(query.trim().toLowerCase()),
  );
  if (sort === 1) visible.reverse();
  if (sort === 2) visible.sort((a, b) => a.title.localeCompare(b.title));
  const selected = items?.find((item) => item.id === selection);
  const canAdd = !!config && !error;
  return (
    <section>
      {compact ? (
        <>
          <div className="grid sm:grid-cols-2 gap-3 sm:gap-4 enter [animation-delay:45ms]">
            {(["pdf", "note"] as const).map((type) => (
              <button
                key={type}
                disabled={!canAdd}

                onClick={() => setSelection(type)}
                className="group relative flex items-center justify-between rounded-xl border bg-panel p-4 sm:p-5 text-left hover:border-accent/40 hover:-translate-y-0.5 hover:bg-raised disabled:cursor-wait"
              >
                <div>
                  <div className="flex gap-2 items-center font-medium text-base tracking-tight">
                    {type === "pdf" ? "Upload PDF" : "New note"}{" "}
                    <ArrowUpRight
                      size={16}
                      className="text-subtle group-hover:text-accent"
                    />
                  </div>
                  <p className="text-muted text-[13px] mt-1">
                    {type === "pdf"
                      ? "Add a document to your library"
                      : "Write down a thought or idea"}
                  </p>
                </div>
                <span
                  className={
                    "w-16 sm:w-20 shrink-0 [&>svg]:w-full [&>svg]:h-auto " +
                    (type === "pdf" ? "text-accent" : "text-muted")
                  }
                >
                  <Paper note={type === "note"} />
                </span>
              </button>
            ))}
          </div>
          <div className="flex items-center justify-between mt-9 mb-4 enter [animation-delay:90ms]">
            <h2 className="text-lg font-medium tracking-tight">
              Recent resources
            </h2>
            <Link
              href="/library"
              className="flex items-center gap-1 text-[13px] text-muted hover:text-accent"
            >
              Open library
              <ChevronRight size={14} />
            </Link>
          </div>
        </>
      ) : (
        <>
          <div className="flex items-center gap-3 mb-6">
            <h1 className="text-[28px] sm:text-[32px] leading-tight font-semibold tracking-[-.045em]">
              Knowledge Library
            </h1>
            {items && (
              <span
                className="px-2 py-0.5 rounded-md text-muted font-mono text-xs border bg-panel"
                aria-label={items.length + " resources"}
              >
                {items.length}
              </span>
            )}
          </div>
          <div className="flex flex-wrap lg:flex-nowrap gap-3 items-center mb-5 enter [animation-delay:40ms]">
            <label className="relative basis-full lg:basis-auto lg:flex-1">
              <Search
                size={16}
                className="absolute top-3 left-3.5 text-muted"
              />
              <input
                type="search"
                aria-label="Search library"
                ref={search}
                placeholder="Search titles and tags"
                className="m-0 pl-10 h-10 border-line bg-panel"
                value={query}
                onChange={(e) => setQuery(e.target.value)}
              />
            </label>
            <div className="flex flex-wrap bg-panel rounded-lg border p-1 mr-auto">
              {[
                ["all", "All"],
                ["pdf", "PDFs"],
                ["note", "Notes"],
                ["website", "Websites"],
                ["youtube", "YouTube"],
              ].map(([id, label]) => (
                <button
                  key={id}
                  aria-pressed={kind === id}
                  onClick={() => {
                    history.replaceState(
                      null,
                      "",
                      id === "all" ? "/library" : "/library?type=" + id,
                    );
                  }}
                  className={
                    "flex-1 h-[32px] px-2 sm:px-3 text-[13px] font-medium rounded-md " +
                    (kind === id
                      ? "bg-line text-ink shadow-sm"
                      : "text-muted hover:text-ink")
                  }
                >
                  {label}
                </button>
              ))}
            </div>
            <Sort sort={sort} choose={choose} />
          </div>
        </>
      )}
      {error ? (
        <div
          role="alert"
          className="p-5 rounded-xl border text-muted flex items-center justify-between"
        >
          {error}
          <Button variant="outline" onClick={() => refresh((n) => n + 1)}>
            Try again
          </Button>
        </div>
      ) : !items ? (
        <div
          role="status"
          aria-label="Loading resources"
          className="rounded-xl border px-5 divide-y"
        >
          {[1, 2, 3].map((i) => (
            <div key={i} className="flex items-center gap-4 py-4">
              <span className="size-9 skeleton" />
              <div className="w-1/2 space-y-2">
                <div className="h-3 skeleton w-2/3" />
                <div className="h-2.5 skeleton w-1/3" />
              </div>
            </div>
          ))}
        </div>
      ) : !visible.length ? (
        <div className="rounded-xl border bg-panel/60 py-10 px-4 text-center enter">
          <div className="size-12 grid place-items-center mx-auto text-accent rounded-xl border border-accent/20 bg-accent/5 mb-4">
            {items.length ? <FolderSearch /> : <BookOpen />}
          </div>
          <h2 className="font-medium tracking-tight text-lg">
            {items.length
              ? "No matching resources"
              : compact
                ? "No recent resources"
                : "Start your library"}
          </h2>
          <p className="text-muted mt-1">
            {items.length
              ? "Try another title, tag or resource type."
              : compact
                ? "Your latest resources will appear here."
                : "Add a PDF, note, website or YouTube transcript."}
          </p>
          {!compact &&
            (items.length ? (
              <Button
                variant="outline"
                className="mt-5"
                onClick={() => {
                  setQuery("");

                  history.replaceState(null, "", "/library");
                }}
              >
                Clear filters
              </Button>
            ) : (
              <div className="mt-5 flex justify-center flex-wrap gap-2">
                <Button onClick={() => setSelection("pdf")}>
                  <Plus size={16} />
                  Upload PDF
                </Button>
                <Button variant="outline" onClick={() => setSelection("note")}>
                  <NotebookPen size={16} />
                  New note
                </Button>
              </div>
            ))}
        </div>
      ) : (
        <div className="border rounded-xl overflow-hidden divide-y bg-panel/45 enter [animation-delay:90ms]">
          <div className="hidden md:grid grid-cols-[1fr_135px_120px_18px] gap-4 px-5 py-3 bg-panel text-xs text-muted">
            <span>Resource</span>
            <span>Added</span>
            <span>Status</span>
          </div>
          <AnimatePresence initial={false}>
            {visible.slice(0, compact ? 3 : undefined).map((item) => {
              const Icon = icons[item.source_type];
              const date = new Date(item.created_at).toLocaleDateString(
                "en-US",
                { month: "short", day: "numeric", year: "numeric" },
              );
              return (
                <motion.button
                  key={item.id}
                  initial={reduce ? false : { opacity: 0, y: 5 }}
                  animate={{ opacity: 1, y: 0 }}
                  exit={
                    reduce
                      ? undefined
                      : {
                          opacity: 0,
                          height: 0,
                          paddingTop: 0,
                          paddingBottom: 0,
                        }
                  }
                  transition={{ duration: reduce ? 0 : 0.18 }}
                  onClick={() => setSelection(item.id)}
                  className="group w-full text-left grid grid-cols-[minmax(0,1fr)_auto] md:grid-cols-[minmax(0,1fr)_135px_120px_18px] items-center py-4 gap-2 md:gap-4 hover:bg-raised px-3 md:px-5 focus-visible:-outline-offset-2"
                >
                  <span className="flex gap-3 items-center min-w-0">
                    <span
                      className={
                        "grid place-items-center size-9 rounded-lg shrink-0 " +
                        (item.source_type === "pdf"
                          ? "bg-accent/10 text-accent"
                          : "bg-raised text-ink border")
                      }
                    >
                      <Icon size={17} />
                    </span>
                    <span className="min-w-0">
                      <span className="block font-medium truncate">
                        {item.title}
                      </span>
                      <span className="block truncate mt-1 text-xs text-muted">
                        {processing(item) && item.progress
                          ? item.progress.stage +
                            (item.progress.total
                              ? " · " +
                                item.progress.processed +
                                "/" +
                                item.progress.total
                              : "")
                          : names[item.source_type]}
                        <span className="md:hidden"> · {date}</span>
                        {item.tags.map((t) => (
                          <span key={t} className="ml-2">
                            #{t}
                          </span>
                        ))}
                      </span>
                    </span>
                  </span>
                  <span className="text-muted hidden md:inline text-[13px]">
                    {date}
                  </span>
                  <Status item={item} />
                  <ChevronRight
                    className="hidden md:block text-subtle group-hover:text-accent"
                    size={16}
                  />
                </motion.button>
              );
            })}
          </AnimatePresence>
        </div>
      )}
      {selection && config && (
        <ResourceDialog
          key={selection}
          onSelect={setSelection}
          item={selected}
          initial={selection}
          config={config}
          onClose={() => setSelection(null)}
          onChange={(message) => {
            notify(message);
            setSelection(null);
            refresh((n) => n + 1);
          }}
        />
      )}
      <div
        role="status"
        className="fixed z-20 bottom-5 left-1/2 -translate-x-1/2 max-w-[94vw]"
      >
        <AnimatePresence>
          {notice && (
            <motion.div
              key={notice}
              initial={{ opacity: 0, y: 8 }}
              animate={{ opacity: 1, y: 0 }}
              exit={{ opacity: 0, y: 5 }}
              transition={{ duration: reduce ? 0 : 0.18 }}
              className="flex items-center gap-3 rounded-xl bg-raised shadow-xl border border-edge pl-4 pr-1 py-1 whitespace-nowrap"
            >
              <CheckCircle2 size={17} className="text-accent" />
              {notice}
              <button
                className="icon-btn"
                aria-label="Dismiss"
                onClick={() => notify("")}
              >
                <X size={15} />
              </button>
            </motion.div>
          )}
        </AnimatePresence>
      </div>
    </section>
  );
}
