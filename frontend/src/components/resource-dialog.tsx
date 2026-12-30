"use client";
import { useState, useRef, useEffect, type FormEvent } from "react";
import { X, Trash2, RotateCw, Upload } from "lucide-react";
import {
  Origin,
  icons,
  names,
  TranscriptFields,
  transcriptData,
} from "./sources";
import { ResourceInsights } from "./resource-insights";
import { Button } from "./ui/button";
import {
  documents,
  processing,
  type Config,
  type Resource,
  type Detail,
} from "@/lib/documents";

function VideoProgress({ item }: { item: Resource }) {
  const job = item.progress;
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    if (!processing(item)) return;
    const id = setInterval(() => setNow(Date.now()), 1000);
    return () => clearInterval(id);
  }, [item]);
  if (!job || item.status === "failed") return null;
  const elapsed = processing(item)
    ? Math.max(0, Math.floor(now / 1000 - job.started_at))
    : Math.round(job.elapsed);
  return (
    <section className="my-4 p-4 bg-field rounded-xl border">
      <div className="flex items-center justify-between gap-2">
        <span role="status" className="font-medium text-accent">
          {job.stage}
        </span>
        <span className="text-muted text-xs tabular-nums">
          {Math.floor(elapsed / 60)}:{String(elapsed % 60).padStart(2, "0")}
        </span>
      </div>
      {processing(item) && (
        <>
          <progress
            aria-label="Video processing"
            className="w-full h-1.5 my-3 accent-accent"
            max={job.total ?? 1}
            value={job.total ? job.processed : undefined}
          />
          <div className="text-xs text-muted">
            {job.total
              ? job.processed + " of " + job.total + " chunks processed. "
              : ""}
            You can leave this page while processing continues.
          </div>
        </>
      )}
    </section>
  );
}

type Props = {
  item?: Resource;
  initial: string;
  config: Config;
  onChange: (message: string) => void;
  onClose: () => void;
  onSelect: (id: string) => void;
};

export default function ResourceDialog({
  item,
  initial,
  config,
  onChange,
  onClose,
  onSelect,
}: Props) {
  const modal = useRef<HTMLDialogElement>(null);
  const [detail, setDetail] = useState<Detail>();
  const [kind, setKind] = useState(
    item?.source_type ?? (initial === "note" ? "note" : "pdf"),
  );
  const [mode, setMode] = useState(item ? "view" : "edit");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [filename, setFilename] = useState("");
  const path = item ? "/" + item.id : "";
  const status = item?.status;
  useEffect(() => {
    const dialog = modal.current!;
    const origin = document.activeElement;
    dialog.showModal();
    return () => {
      dialog.close();
      if (origin instanceof HTMLElement && origin.isConnected)
        origin.focus({ preventScroll: true });
    };
  }, []);
  useEffect(() => {
    if (!path) return;
    let active = true;
    documents<Detail>(path)
      .then((data) => {
        if (active) setDetail(data);
      })
      .catch((err) => {
        if (active) setError(err.message);
      });
    return () => {
      active = false;
    };
  }, [path, status]);

  async function send(url: string, method: string, body?: FormData | object) {
    setBusy(true);
    setError("");
    try {
      await documents(url, method, body);
      onChange(
        method === "DELETE"
          ? "Resource deleted"
          : url.endsWith("/retry")
            ? "Processing restarted"
            : item
              ? "Changes saved"
              : kind === "pdf"
                ? "PDF uploaded"
                : kind === "note"
                  ? "Note created"
                  : "Import started",
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Please try again.");
      setBusy(false);
    }
  }
  function save(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    const tags = String(form.get("tags"))
      .split(",")
      .map((t) => t.trim())
      .filter(Boolean);
    const title = String(form.get("title")).trim();
    if (!item && (kind === "website" || kind === "youtube")) {
      void send("/url", "POST", {
        url: form.get("url"),
        title: title || undefined,
        tags,
        source_type: kind,
        ...transcriptData(form),
      });
    } else if (!item && kind === "pdf") {
      const file = form.get("file") as File;
      if (file.size > config.max_pdf_mb * 1024 ** 2) {
        setError("Select a smaller PDF.");
        return;
      }
      void send("/upload", "POST", form);
    } else {
      void send(item ? path : "/notes", item ? "PATCH" : "POST", {
        title,
        tags,
        ...(kind === "note" ? { body: form.get("body") } : {}),
      });
    }
  }
  const waiting = item && processing(item);
  return (
    <dialog
      ref={modal}
      className="w-[min(94vw,620px)] max-h-[90dvh] p-5 sm:p-6"
      aria-labelledby="resource-heading"
      onCancel={(event) => {
        event.preventDefault();
        if (!busy) onClose();
      }}
    >
      <header className="flex items-start gap-3 justify-between mb-6">
        <h2
          id="resource-heading"
          className="text-xl font-semibold tracking-tight wrap-anywhere"
        >
          {!item
            ? "Add resource"
            : mode === "delete"
              ? "Delete resource?"
              : mode === "edit"
                ? "Edit resource"
                : item.title}
        </h2>
        <button
          aria-label="Close resource"
          disabled={busy}
          onClick={onClose}
          className="icon-btn -mr-2 -mt-1"
        >
          <X size={19} />
        </button>
      </header>
      {mode === "delete" ? (
        <>
          <p className="text-muted mb-6 wrap-anywhere enter">
            Delete “{item?.title}” and all its stored content? This cannot be
            undone.
          </p>
          <div className="flex justify-end gap-2">
            <Button
              variant="ghost"
              disabled={busy}
              onClick={() => setMode("view")}
            >
              Cancel
            </Button>
            <Button
              disabled={busy}
              className="bg-danger hover:bg-danger/90"
              onClick={() => send(path, "DELETE")}
            >
              Confirm delete
            </Button>
          </div>
        </>
      ) : mode === "view" && item ? (
        <>
          <div className="flex gap-2 flex-wrap items-center text-muted text-xs">
            <span className="uppercase font-mono">{kind}</span>·
            <span className="capitalize">{item.status}</span>·{" "}
            {item.chunk_count} {item.chunk_count === 1 ? "chunk" : "chunks"}
            {item.tags.map((tag) => (
              <span
                key={tag}
                className="bg-raised px-2 py-1 rounded wrap-anywhere"
              >
                #{tag}
              </span>
            ))}
          </div>
          {kind === "youtube" && <VideoProgress item={item} />}
          {detail?.source_info?.thumbnail && (
            // eslint-disable-next-line @next/next/no-img-element
            <img
              src={detail.source_info.thumbnail}
              referrerPolicy="no-referrer"
              alt=""
              width={240}
              height={135}
              className="mt-3 rounded-lg aspect-video object-cover"
            />
          )}
          <Origin
            url={item.source_url}
            label={kind === "youtube" ? "Open YouTube video" : undefined}
          />
          {detail?.source_info && (
            <div className="text-xs text-muted wrap-anywhere">
              {[
                detail.source_info.publisher,
                detail.source_info.author,
                detail.source_info.published,
                detail.source_info.transcript,
                detail.source_info.timed === false &&
                  "No timestamps • citations open the video",
                detail.source_info.language &&
                  "Language " +
                    detail.source_info.language +
                    (detail.source_info.mixed_script ? " (mixed script)" : ""),
                detail.source_info.caption_type &&
                  detail.source_info.caption_type !== "unknown" &&
                  detail.source_info.caption_type + " captions",
                detail.source_info.segment_count &&
                  detail.source_info.segment_count + " segments",
              ]
                .filter(Boolean)
                .join(" · ")}
              {detail.source_info.captions_url && (
                <div>
                  <Origin
                    label="Caption source"
                    url={detail.source_info.captions_url}
                  />
                </div>
              )}
            </div>
          )}
          {item.progress?.stage === "Transcript assistance required" &&
            item.status === "failed" && (
              <h3 className="mt-4 font-medium">
                Transcript assistance required
              </h3>
            )}
          {item.error && (
            <p role="alert" className="mt-5 text-danger">
              {item.error}
            </p>
          )}
          {item.status === "failed" && kind === "youtube" && (
            <form
              id="transcript-retry"
              className="mt-3"
              onSubmit={(e) => {
                e.preventDefault();
                void send(
                  path + "/retry",
                  "POST",
                  transcriptData(new FormData(e.currentTarget)),
                );
              }}
            >
              <TranscriptFields
                retry
                preferred={detail?.source_info?.preferred_language}
              />
            </form>
          )}
          {detail?.status === "completed" && (
            <ResourceInsights detail={detail} onSelect={onSelect} />
          )}
          <div
            tabIndex={0}
            role="region"
            aria-label="Original content"
            className="enter my-5 bg-field rounded-xl border p-5 max-h-[48dvh] overflow-y-auto wrap-anywhere"
          >
            {!detail ? (
              <div
                role="status"
                aria-label="Loading preview"
                className="space-y-3"
              >
                <div className="skeleton h-3" />
                <div className="skeleton h-3 w-3/4" />
              </div>
            ) : detail.body ? (
              <p className="whitespace-pre-wrap leading-7 text-[15px]">
                {detail.body}
              </p>
            ) : detail.preview.length ? (
              <>
                <h3 className="eyebrow mb-4">Extracted text · Preview</h3>
                {detail.preview.map((chunk, i) => (
                  <section key={i} className="mb-5">
                    <h4 className="text-xs text-accent mb-2">
                      {chunk.page ? (
                        "Page " + chunk.page
                      ) : chunk.seconds != null ? (
                        <Origin url={item.source_url} seconds={chunk.seconds} />
                      ) : null}
                    </h4>
                    <p className="whitespace-pre-wrap leading-7 text-[15px]">
                      {chunk.content}
                    </p>
                  </section>
                ))}
              </>
            ) : (
              <p className="text-muted">
                {waiting
                  ? "Processing resource…"
                  : "No extracted text available."}
              </p>
            )}
          </div>
          <div className="flex flex-wrap gap-2 justify-end">
            <Button
              className="mr-auto"
              disabled={busy || waiting}
              variant="ghost"
              onClick={() => setMode("delete")}
            >
              <Trash2 size={15} />
              Delete
            </Button>
            {item.status === "failed" && (
              <Button
                variant="outline"
                disabled={busy}
                form={kind === "youtube" ? "transcript-retry" : undefined}
                onClick={
                  kind === "youtube"
                    ? undefined
                    : () => send(path + "/retry", "POST")
                }
              >
                <RotateCw size={15} />
                Retry
              </Button>
            )}
            <Button
              disabled={busy || waiting || !detail}
              onClick={() => setMode("edit")}
            >
              Edit
            </Button>
          </div>
        </>
      ) : (
        <form onSubmit={save} className="enter space-y-4">
          {!item && (
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-1 p-1 bg-canvas rounded-xl border">
              {(["pdf", "note", "website", "youtube"] as const).map((type) => {
                const Icon = icons[type];
                return (
                  <Button
                    type="button"
                    key={type}
                    variant="outline"
                    aria-pressed={kind === type}
                    className={
                      kind === type
                        ? "h-9 text-accent border-transparent bg-raised"
                        : "h-9 text-muted border-transparent"
                    }
                    disabled={busy}
                    onClick={() => {
                      setKind(type);
                      setError("");
                      setFilename("");
                    }}
                  >
                    <Icon size={16} />
                    {names[type]}
                  </Button>
                );
              })}
            </div>
          )}
          {!item && (kind === "website" || kind === "youtube") && (
            <div key={kind} className="space-y-3 enter">
              <label className="block">
                {names[kind]} URL
                <input
                  name="url"
                  type="url"
                  maxLength={2048}
                  required
                  disabled={busy}
                  placeholder={
                    kind === "website"
                      ? "https://example.com/article"
                      : "https://www.youtube.com/watch?v=…"
                  }
                />
              </label>
              <p className="text-xs text-muted leading-5">
                {kind === "website"
                  ? "Use a public article that can be read without signing in."
                  : "We check publishers first, then Supadata if configured. Attach your own captions to skip automatic lookup."}
              </p>
              {kind === "youtube" && <TranscriptFields />}
            </div>
          )}
          {!item && kind === "pdf" && (
            <label className="relative block cursor-pointer rounded-lg border border-dashed border-accent/50 bg-accent/5 p-6 text-center hover:bg-accent/10 transition-colors focus-within:border-accent">
              <Upload size={22} className="mx-auto mb-3 text-accent" />
              <span className="block truncate">
                {filename || "Choose a PDF or drop it here"}
              </span>
              <span className="text-xs text-muted">
                Up to {config.max_pdf_mb} MB · 300 pages
              </span>
              <input
                type="file"
                name="file"
                disabled={busy}
                required
                aria-label="PDF file"
                accept=".pdf,application/pdf"
                className="absolute inset-0 w-full h-full opacity-0 cursor-pointer mt-0"
                onChange={(e) => setFilename(e.target.files?.[0]?.name ?? "")}
              />
            </label>
          )}
          <label className="block">
            Title
            <input
              name="title"
              required={!!item || kind === "note"}
              maxLength={200}
              defaultValue={item?.title}
              placeholder={
                kind === "pdf"
                  ? "Use PDF filename"
                  : kind === "note"
                    ? "Note title"
                    : "Use the source title"
              }
              className="bg-field"
              disabled={busy}
            />
          </label>
          {kind === "note" && (
            <label className="block">
              Note text
              <textarea
                name="body"
                disabled={busy}
                required
                maxLength={100000}
                rows={6}
                defaultValue={detail?.body ?? ""}
                placeholder="Write your note…"
                className="block bg-field border rounded-lg w-full mt-2 p-4 text-base leading-6"
              />
            </label>
          )}
          <label className="block">
            Tags
            <input
              name="tags"
              placeholder="Separate tags with commas"
              autoComplete="off"
              defaultValue={item?.tags.join(", ")}
              className="bg-field"
              disabled={busy}
            />
          </label>
          <p className="text-xs text-muted leading-5 border-b pb-4">
            {config.provider === "gemini"
              ? "Extracted text is sent to Google Gemini to generate embeddings."
              : "Embeddings are generated locally. Chat and summaries use Gemini."}
          </p>
          <div className="flex justify-end gap-2">
            <Button
              type="button"
              disabled={busy}
              variant="ghost"
              onClick={() => (item ? setMode("view") : onClose())}
            >
              Cancel
            </Button>
            <Button disabled={busy}>
              {busy
                ? "Saving…"
                : item
                  ? "Save changes"
                  : kind === "note"
                    ? "Save note"
                    : kind === "pdf"
                      ? "Upload PDF"
                      : kind === "website"
                        ? "Import website"
                        : "Import video"}
            </Button>
          </div>
        </form>
      )}
      {error && (
        <p className="mt-4 text-danger enter" role="alert">
          {error}
        </p>
      )}
    </dialog>
  );
}
