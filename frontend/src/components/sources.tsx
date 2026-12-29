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
        Caption URL or pasted transcript
      </summary>
      <p className="text-xs text-muted mt-3 leading-5">
        Use captions you have permission to import. Choose one option. Include
        timestamps for links to the video.
      </p>
      <label className="block mt-3">
        Caption URL
        <input
          type="url"
          name="captions_url"
          maxLength={2048}
          placeholder="Public .vtt or .srt file"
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
