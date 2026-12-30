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
export function TranscriptFields({
  retry = false,
  preferred,
}: {
  retry?: boolean;
  preferred?: string;
}) {
  return (
    <>
      <label className="block text-sm mt-3 mb-3">
        Preferred caption language
        <select
          name="preferred_language"
          defaultValue={preferred ?? ""}
          className="mt-2"
        >
          <option value="">Automatic (available captions)</option>
          {Object.entries({
            en: "English",
            hi: "Hindi",
            es: "Spanish",
            fr: "French",
            de: "German",
            pt: "Portuguese",
            zh: "Chinese",
            ja: "Japanese",
            ko: "Korean",
            it: "Italian",
            ar: "Arabic",
            ru: "Russian",
            bn: "Bengali",
            ta: "Tamil",
            te: "Telugu",
            ur: "Urdu",
            tr: "Turkish",
          }).map(([code, name]) => (
            <option key={code} value={code}>
              {name}
            </option>
          ))}
        </select>
      </label>
      <details open={retry} className="text-sm rounded-lg border p-3">
        <summary className="cursor-pointer text-muted">
          Add captions or transcript
        </summary>
        <p className="text-xs text-muted mt-3 leading-5">
          Copy an authorized transcript from YouTube’s “Show transcript” panel
          or Tactiq. Keep timestamps for links to exact moments. Untimed text
          links to the video only.
        </p>
        <Origin
          url="https://tactiq.io/tools/youtube-transcript"
          label="Open Tactiq transcript tool"
        />
        <p className="text-xs text-muted">
          Paste below or choose a file or public caption URL.{" "}
          {retry && "Then select Retry to keep this resource."}
        </p>
        <label className="block mt-3">
          Caption URL
          <input
            type="url"
            name="captions_url"
            onInput={(e) =>
              (
                e.currentTarget.form?.elements.namedItem(
                  "caption_file",
                ) as HTMLInputElement
              )?.setCustomValidity("")
            }
            maxLength={2048}
            placeholder="Public VTT, SRT or publisher page"
          />
        </label>
        <label className="block mt-3">
          Caption file (VTT, SRT, TXT or JSON)
          <input
            name="caption_file"
            type="file"
            accept=".vtt,.srt,.txt,.json"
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
                target.value = "";
                input.setCustomValidity("Reading captions…");
                if (file.size > 4000000) throw Error();
                const text = await file.text();
                if (text.length > 1000000 || !text.trim()) throw Error();
                input.setCustomValidity("");
                target.value = text;
                (
                  form.elements.namedItem("captions_url") as HTMLInputElement
                ).value = "";
              } catch {
                input.value = "";
                input.setCustomValidity(
                  "Choose a readable transcript up to 1,000,000 characters.",
                );
                input.reportValidity();
              }
            }}
          />
        </label>
        <label className="block mt-3">
          Transcript
          <textarea
            rows={4}
            name="transcript"
            onInput={(e) =>
              (
                e.currentTarget.form?.elements.namedItem(
                  "caption_file",
                ) as HTMLInputElement
              )?.setCustomValidity("")
            }
            maxLength={1000000}
            placeholder={"0:00 Introduction…\n1:15 Main topic…"}
          />
        </label>
      </details>
    </>
  );
}
export function transcriptData(form: FormData) {
  return {
    preferred_language:
      String(form.get("preferred_language") ?? "") || undefined,
    captions_url: String(form.get("captions_url") ?? "").trim() || undefined,
    transcript: String(form.get("transcript") ?? "").trim() || undefined,
  };
}
