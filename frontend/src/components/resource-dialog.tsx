"use client";
import { useState, useRef, useEffect, type FormEvent } from "react";
import {
  X,
  NotebookPen,
  FileText,
  Trash2,
  RotateCw,
  Upload,
} from "lucide-react";
import { Button } from "./ui/button";
import {
  documents,
  processing,
  type Config,
  type Resource,
  type Detail,
} from "@/lib/documents";

type Props = {
  item?: Resource;
  initial: string;
  config: Config;
  onChange: (message: string) => void;
  onClose: () => void;
};

export default function ResourceDialog({
  item,
  initial,
  config,
  onChange,
  onClose,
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
                : "Note created",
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
    if (!item && kind === "pdf") {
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
          {item.error && (
            <p role="alert" className="mt-5 text-danger">
              {item.error}
            </p>
          )}
          <div className="enter my-5 bg-field rounded-xl border p-5 max-h-[48dvh] overflow-y-auto wrap-anywhere">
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
                      Page {chunk.page}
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
                  ? "Processing your PDF…"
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
                onClick={() => send(path + "/retry", "POST")}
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
            <div className="grid grid-cols-2 gap-1 p-1 bg-canvas rounded-xl border">
              {(["pdf", "note"] as const).map((type) => (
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
                  {type === "pdf" ? (
                    <>
                      <FileText size={16} />
                      PDF
                    </>
                  ) : (
                    <>
                      <NotebookPen size={16} />
                      Note
                    </>
                  )}
                </Button>
              ))}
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
              placeholder={kind === "pdf" ? "Use PDF filename" : "Note title"}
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
              : "Text is processed locally. Your content stays on this server."}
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
                    : "Upload PDF"}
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
