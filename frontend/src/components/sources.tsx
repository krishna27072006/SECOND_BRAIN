import { FileText, Globe, NotebookPen, Play, ArrowUpRight } from "lucide-react";
import type { Source } from "@/lib/chat";
export const icons = {
  pdf: FileText,
  note: NotebookPen,
  website: Globe,
  youtube: Play,
};
export const names = {
  pdf: "PDF",
  note: "Note",
  website: "Website",
  youtube: "YouTube",
};
function time(seconds: number) {
  return Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}
export function sourceLabel(source: Source) {
  if (source.page) return "PDF · Page " + source.page;
  if (source.source_type === "youtube")
    return (
      "YouTube" + (source.seconds != null ? " · " + time(source.seconds) : "")
    );
  if (source.source_type === "website") return "Website";
  return "Personal note";
}
export function Origin({
  url,
  seconds,
  label,
}: {
  url?: string | null;
  seconds?: number | null;
  label?: string;
}) {
  if (!url || !/^https?:\/\//i.test(url)) return null;
  const href = seconds != null ? url + "&t=" + seconds + "s" : url;
  return (
    <a
      className="my-2 inline-flex max-w-full gap-1 items-center text-accent hover:underline text-[13px]"
      href={href}
      target="_blank"
      rel="noopener noreferrer"
    >
      <span className="truncate">
        {label ?? (seconds != null ? "Watch at " + time(seconds) : url)}
      </span>
      <ArrowUpRight size={14} />
    </a>
  );
}
export function TranscriptFields() {
  return (
    <details className="text-sm rounded-lg border p-3">
      <summary className="cursor-pointer text-muted">
        Add captions or transcript
      </summary>
      <p className="text-xs text-muted mt-3 leading-5">
        Use captions you have permission to import. If YouTube offers
        &ldquo;Show transcript&rdquo; in the video description, copy the text
        with timestamps and paste it below. Alternatively, choose a file or
        public link.
      </p>
      <label className="block mt-3">
        Caption URL
        <input
          type="url"
          name="captions_url"
          maxLength={2048}
          placeholder="Public VTT, SRT or publisher page"
        />
      </label>
      <label className="block mt-3">
        Caption file (VTT, SRT or TXT)
        <input
          type="file"
          accept=".vtt,.srt,.txt"
          onChange={async (e) => {
            const input = e.currentTarget,
              file = input.files?.[0],
              form = input.form;
            if (!file || !form) return;
            input.setCustomValidity("");
            const target = form.elements.namedItem(
              "transcript",
            ) as HTMLTextAreaElement;
            try {
              if (file.size > 400000) throw Error();
              const text = await file.text();
              if (text.length > 100000 || !text.trim()) throw Error();
              target.value = text;
              (
                form.elements.namedItem("captions_url") as HTMLInputElement
              ).value = "";
            } catch {
              input.value = "";
              input.setCustomValidity(
                "Choose a readable transcript up to 100,000 characters.",
              );
              input.reportValidity();
              input.setCustomValidity("");
            }
          }}
        />
      </label>
      <label className="block mt-3">
        Transcript
        <textarea
          rows={4}
          name="transcript"
          maxLength={100000}
          placeholder={"0:00 Introduction…\n1:15 Main topic…"}
        />
      </label>
    </details>
  );
}
export function transcriptData(form: FormData) {
  return {
    captions_url: String(form.get("captions_url") ?? "").trim() || undefined,
    transcript: String(form.get("transcript") ?? "").trim() || undefined,
  };
}
