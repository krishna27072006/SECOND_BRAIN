"use client";
import { useState, useEffect, useRef } from "react";
import { motion } from "motion/react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  Network,
  RefreshCw,
  RotateCcw,
  Search,
  X,
  BookOpen,
} from "lucide-react";
import { api, type Source } from "@/lib/chat";
import { documents, type Config, type Resource } from "@/lib/documents";
import ResourceDialog from "../resource-dialog";
import { Origin, sourceLabel } from "../sources";
import { Button } from "../ui/button";
import Canvas, { human, symbols, type Picked, type MapData } from "./canvas";

type Item = {
  id: string;
  title: string;
  source_type: Resource["source_type"];
  graph_status: string;
  remaining?: number;
  graph_error?: string;
};
type Jobs = {
  items: Item[];
  counts: Record<string, number>;
  batch: number;
  more: boolean;
};
type Details = {
  id: string;
  name: string;
  kind: string;
  evidence: Source[];
  aliases?: string[];
  more: boolean;
};
const relationships =
  "IS_A PART_OF RELATED_TO USES DEPENDS_ON COMPARES_WITH DEVELOPED_BY APPLIES_TO EXPLAINS CAUSES SUPPORTS".split(
    " ",
  );
const initial = {
  q: "",
  kind: "",
  relation: "",
  resource: "",
  connected: "",
  center: "",
  offset: "0",
};
const compact = "mt-0 h-10 min-w-0 px-3 text-sm";
function params(filter: Record<string, string>) {
  return new URLSearchParams(
    Object.entries(filter).filter(([, v]) => v),
  ).toString();
}
function Pager({
  offset,
  more,
  go,
  size,
}: {
  offset: number;
  more: boolean;
  go: (x: number) => void;
  size: number;
}) {
  if (!offset && !more) return null;
  return (
    <div className="flex gap-1 items-center text-xs">
      <Button
        variant="ghost"
        className="size-8 p-0"
        aria-label="Previous page"
        disabled={!offset}
        onClick={() => go(offset - size)}
      >
        <ChevronLeft size={15} />
      </Button>
      {1 + offset / size}
      <Button
        variant="ghost"
        aria-label="Next page"
        className="size-8 p-0"
        disabled={!more}
        onClick={() => go(offset + size)}
      >
        <ChevronRight size={15} />
      </Button>
    </div>
  );
}
export default function Graph() {
  const [filter, setFilter] = useState(initial),
    [pick, setPick] = useState<Picked>(),
    [jobs, setJobs] = useState<Jobs>(),
    [data, setData] = useState<MapData>(),
    [rev, refresh] = useState(0),
    [page, setPage] = useState(0),
    [error, setError] = useState(""),
    [sending, busy] = useState(false),
    [cursor, setCursor] = useState(""),
    [manual, manage] = useState(false);
  const [preview, setPreview] = useState<{ item: Resource; config: Config }>();
  const [details, setDetails] = useState<Details>(),
    [neighbors, setNeighbors] = useState<MapData>(),
    [proofPage, proofs] = useState(0);
  const confirmation = useRef<HTMLDialogElement>(null);
  const panel = useRef<HTMLElement>(null);
  const count = jobs?.counts ?? {};
  const running =
    (count.queued || 0) + (count.extracting || 0) + (count.retrying || 0);
  const missing = (count.idle || 0) + (count.failed || 0);
  const query = params(filter);
  useEffect(() => {
    let live = true;
    let timer: ReturnType<typeof setTimeout>;
    const load = async () => {
      try {
        const next = await api<Jobs>("graph/status?offset=" + page);
        if (!live) return;
        setJobs(next);
        if (
          next.counts.queued ||
          next.counts.extracting ||
          next.counts.retrying
        )
          timer = setTimeout(load, 2500);
      } catch {
        if (live) setError("Unable to load generation status.");
      }
    };
    void load();
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [rev, page]);
  useEffect(() => {
    let live = true;
    const timer = setTimeout(
      () =>
        api<MapData>("graph?" + query)
          .then((d) => {
            if (live) setData(d);
          })
          .catch(() => {
            if (live)
              setError(
                "Unable to load this graph. Reset filters or try again.",
              );
          }),
      filter.q ? 220 : 0,
    );
    return () => {
      live = false;
      clearTimeout(timer);
    };
  }, [query, rev, running, filter.q]);
  useEffect(() => {
    if (!pick) return;
    let live = true;
    const resource = filter.resource;
    const detail =
      "graph/" +
      (pick.edge ? "relationships/" : "entities/") +
      pick.id +
      "?" +
      params({ resource, offset: String(proofPage) });
    void Promise.all([
      api<Details>(detail),
      pick.edge
        ? undefined
        : api<MapData>(
            "graph/entities/" +
              pick.id +
              "/connections?" +
              params({ resource }),
          ),
    ])
      .then(([d, n]) => {
        if (live) {
          setDetails(d);
          setNeighbors(n);
          panel.current?.scrollTo(0, 0);
        }
      })
      .catch(() => {
        if (live) setError("Evidence has changed. Refresh the graph.");
      });
    return () => {
      live = false;
    };
  }, [pick, proofPage, filter.resource, rev]);
  function select(p?: Picked) {
    manage(false);
    setPick(p);
    setDetails(undefined);
    proofs(0);
    setNeighbors(undefined);
    if (p && window.innerWidth < 1024)
      panel.current?.scrollIntoView({ block: "nearest" });
  }
  function change(updates: Partial<typeof filter>) {
    setFilter({ ...filter, offset: "0", ...updates });
    select();
    setError("");
    setData(undefined);
  }
  async function generate(resource = "", rebuild = false, enrich = false) {
    busy(true);
    setError("");
    try {
      const response = await api<{ after?: string }>(
        "graph/generate?" +
          params({
            resource,
            rebuild: String(rebuild),
            enrich: String(enrich),
            after: rebuild ? cursor : "",
          }),
        "POST",
      );
      if (rebuild) setCursor(response.after || "");
      refresh((x) => x + 1);
      manage(true);
      setPick(undefined);
    } catch {
      setError("Could not queue generation. Please retry later.");
    } finally {
      busy(false);
    }
  }
  async function open(id: string) {
    try {
      const [item, config] = await Promise.all([
        documents<Resource>("/" + id),
        documents<Config>("/config"),
      ]);
      setPreview({ item, config });
    } catch {
      setError("This resource is no longer accessible.");
    }
  }
  const reset = () => change(initial);
  const filtered = Object.values({ ...filter, offset: "" }).some(Boolean);
  const filters = (
    name: "kind" | "resource" | "relation",
    label: string,
    options: string[][],
  ) => (
    <select
      className={compact}
      aria-label={label}
      value={filter[name]}
      onChange={(e) => change({ [name]: e.target.value, center: "" })}
    >
      <option value="">{label}</option>
      {options.map(([id, title]) => (
        <option value={id} key={id}>
          {title}
        </option>
      ))}
    </select>
  );
  return (
    <main className="knowledge px-4 py-5 md:px-6 max-w-[1900px] mx-auto">
      <div className="flex flex-wrap gap-3 mb-4 items-center justify-between">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight">
            Knowledge graph
          </h1>
          <p className="text-muted text-sm mt-1">
            {data?.totals
              ? `Workspace · ${data.totals.nodes} nodes · ${data.totals.links} links`
              : "Select a concept or connection to inspect its sources."}
          </p>
        </div>
        <div className="flex gap-2">
          <Button
            variant="outline"
            onClick={() => {
              select();
              manage(!manual);
            }}
          >
            <BookOpen size={16} />
            Resources{running > 0 && " · " + running + " active"}
          </Button>
          {!!missing && (
            <Button disabled={sending} onClick={() => generate()}>
              <Network size={16} />
              Generate {Math.min(missing, jobs?.batch || 0)}
            </Button>
          )}
        </div>
      </div>
      <div className="grid grid-cols-2 sm:grid-cols-3 xl:grid-cols-[1.4fr_1fr_1fr_1.1fr_auto_auto] gap-2 mb-4">
        <label className="relative col-span-2 sm:col-span-1">
          <Search size={16} className="absolute left-3 top-3 text-muted" />
          <input
            type="search"
            aria-label="Search concepts"
            maxLength={100}
            placeholder="Search concepts"
            value={filter.q}
            className={compact + " pl-9"}
            onChange={(e) => change({ q: e.target.value, center: "" })}
          />
        </label>
        {filters(
          "kind",
          "All entity types",
          Object.keys(symbols).map((x) => [x, x]),
        )}
        {filters(
          "relation",
          "All relationships",
          relationships.map((x) => [x, human(x)]),
        )}
        {filters(
          "resource",
          "All resources",
          jobs?.items.map((x) => [x.id, x.title]) ?? [],
        )}
        <Button
          variant="outline"
          aria-pressed={!!filter.connected}
          onClick={() => change({ connected: filter.connected ? "" : "true" })}
        >
          {filter.connected ? "Show all" : "Hide isolated"}
        </Button>
        <Button variant="ghost" onClick={reset}>
          <RotateCcw size={14} />
          Reset
        </Button>
      </div>
      {error && (
        <div role="alert" className="text-danger mb-3">
          {error}{" "}
          <button
            className="underline"
            onClick={() => {
              setError("");
              refresh((x) => x + 1);
            }}
          >
            Retry
          </button>
        </div>
      )}
      <div className="grid grid-cols-1 lg:grid-cols-[minmax(0,1fr)_310px] xl:grid-cols-[minmax(0,1fr)_340px] gap-3">
        <section
          aria-label="Graph canvas"
          className="relative rounded-2xl border overflow-hidden h-[56dvh] lg:h-[calc(100dvh-236px)] min-h-[390px] isolate"
        >
          {!data ? (
            <div
              className="skeleton h-full"
              role="status"
              aria-label="Loading concepts"
            />
          ) : data.nodes.length ? (
            <Canvas
              key={query + rev + data.nodes.map((n) => n.id).join()}
              data={data}
              pick={pick}
              select={select}
            />
          ) : (
            <div className="flex flex-col items-center justify-center text-center h-full gap-3 p-5">
              <Network size={32} className="text-accent" />
              <h2 className="text-lg font-medium">
                {filtered
                  ? "No matching concepts"
                  : running
                    ? "Building your graph"
                    : "No connections yet"}
              </h2>
              <p className="max-w-sm text-muted">
                {filtered
                  ? "Try a different search or filter."
                  : running
                    ? "Your sources remain available while Gemini extracts evidence."
                    : jobs?.items.length
                      ? "Generate a graph from your indexed resources. Some sources may have no supported concepts."
                      : "Add a resource to start exploring connections."}
              </p>
              {filtered ? (
                <Button onClick={reset} variant="outline">
                  Clear filters
                </Button>
              ) : !jobs?.items.length ? (
                <Button asChild>
                  <a href="/library?add=1">Add resource</a>
                </Button>
              ) : null}
            </div>
          )}
          {data && (
            <div className="absolute top-3 left-3 flex gap-2 items-center px-3 py-1.5 rounded-lg border bg-panel text-xs text-muted">
              {filter.center ? "One hop · " : "View · "}
              {data.nodes.length} nodes · {data.edges.length}
              {data.clipped ? "+" : ""} links{" "}
              <Pager
                offset={+filter.offset}
                more={data.more}
                go={(v) => change({ offset: String(v) })}
                size={20}
              />
            </div>
          )}
        </section>
        <aside
          ref={panel}
          aria-label="Graph inspector"
          className="bg-panel p-4 rounded-2xl border lg:h-[calc(100dvh-236px)] min-h-[390px] overflow-auto scroll-mt-16"
        >
          {pick ? (
            <>
              <div className="flex justify-between items-center mb-3">
                <span className="eyebrow">
                  {pick.edge ? "Relationship" : "Entity"}
                </span>
                <button
                  className="icon-btn"
                  aria-label="Close details"
                  onClick={() => select()}
                >
                  <X size={16} />
                </button>
              </div>
              {details ? (
                <motion.div
                  key={details.id}
                  initial={{ opacity: 0 }}
                  animate={{ opacity: 1 }}
                  transition={{ duration: 0.14 }}
                >
                  <h2 className="text-xl tracking-tight font-semibold wrap-anywhere">
                    {details.name}
                  </h2>
                  <p className="text-accent capitalize mt-1">
                    {human(details.kind)}
                  </p>
                  {!!details.aliases?.length && (
                    <p className="text-muted mt-1">
                      Also known as {details.aliases.join(", ")}
                    </p>
                  )}
                  {neighbors && (
                    <>
                      <Button
                        variant="outline"
                        className="my-4 w-full"
                        onClick={() =>
                          change({
                            ...initial,
                            resource: filter.resource,
                            center: pick.id,
                          })
                        }
                      >
                        <Network size={16} />
                        Explore neighbors
                      </Button>
                      {neighbors.edges.map((e) => {
                        const other = neighbors.nodes.find(
                          (n) =>
                            n.id ===
                            (e.source === pick.id ? e.target : e.source),
                        );
                        return (
                          other && (
                            <div
                              className="flex gap-2 py-1.5 items-center"
                              key={e.id}
                            >
                              <button
                                className="text-xs text-muted hover:text-accent"
                                onClick={() => select({ id: e.id, edge: true })}
                              >
                                {e.source === pick.id ? "" : "← "}
                                {human(e.kind)}
                                {e.source === pick.id ? " →" : ""}
                              </button>
                              <button
                                className="truncate hover:text-accent"
                                onClick={() =>
                                  select({ id: other.id, edge: false })
                                }
                              >
                                {other.name}
                              </button>
                            </div>
                          )
                        );
                      })}
                    </>
                  )}
                  <div className="flex justify-between items-center mt-5">
                    <h3 className="eyebrow">Source evidence</h3>
                    <Pager
                      offset={proofPage}
                      size={10}
                      more={details.more}
                      go={proofs}
                    />
                  </div>
                  {details.evidence.map((s, i) => (
                    <article key={i} className="border-t pt-3 mt-3">
                      <button
                        className="text-left flex w-full gap-2 items-center text-accent"
                        onClick={() => open(s.document_id)}
                      >
                        <span className="truncate">{s.title}</span>
                        <ArrowRight size={14} />
                      </button>
                      <p className="text-xs text-muted mt-1">
                        {sourceLabel(s)}
                      </p>
                      <blockquote className="mt-2 leading-6 wrap-anywhere">
                        {s.quote}
                      </blockquote>
                      <Origin url={s.source_url} seconds={s.seconds} />
                    </article>
                  ))}
                </motion.div>
              ) : (
                <div className="skeleton h-40" />
              )}
            </>
          ) : manual || !data?.nodes.length ? (
            <>
              <div className="flex items-center justify-between">
                <h2 className="font-semibold">Graph generation</h2>
                <Pager
                  offset={page}
                  size={50}
                  more={!!jobs?.more}
                  go={setPage}
                />
              </div>
              <p
                role="status"
                className="text-muted mt-2 mb-3 text-xs leading-5"
              >
                {Object.entries(count)
                  .map(([k, n]) => n + " " + k)
                  .join(" · ") || "No indexed resources"}
              </p>
              {jobs?.items.map((x) => (
                <div
                  key={x.id}
                  className="flex gap-2 items-center py-3 border-t"
                >
                  <button
                    className="text-left flex-1 min-w-0"
                    onClick={() => change({ ...initial, resource: x.id })}
                  >
                    <span className="block truncate">{x.title}</span>
                    <span className="text-xs text-muted capitalize">
                      {x.source_type} · {x.graph_status}
                    </span>
                    {x.graph_error && (
                      <span className="text-danger text-xs block">
                        {x.graph_error}
                      </span>
                    )}
                  </button>
                  {!!x.remaining &&
                    ["ready", "empty"].includes(x.graph_status) && (
                      <Button
                        variant="outline"
                        className="h-8 px-2"
                        disabled={sending}
                        title={
                          x.remaining + " unsampled chunks · one Gemini pass"
                        }
                        onClick={() => generate(x.id, false, true)}
                      >
                        Enrich
                      </Button>
                    )}
                  {["idle", "failed"].includes(x.graph_status) && (
                    <Button
                      className="h-8 px-2"
                      variant="outline"
                      disabled={sending}
                      onClick={() => generate(x.id)}
                    >
                      {x.graph_status === "failed" ? "Retry" : "Generate"}
                    </Button>
                  )}
                </div>
              ))}
              {!!jobs?.items.length && (
                <Button
                  variant="outline"
                  className="mt-5 w-full"
                  disabled={sending || !!running}
                  onClick={() => confirmation.current?.showModal()}
                >
                  <RefreshCw size={15} />
                  {cursor ? "Rebuild next batch" : "Rebuild graph"}
                </Button>
              )}
            </>
          ) : (
            <>
              <h2 className="font-semibold">Concepts in view</h2>
              <p className="text-muted text-xs my-2">
                Explore a concept to see its neighbors.
              </p>
              {data.nodes.map((n) => {
                const Icon = symbols[n.kind];
                return (
                  <button
                    key={n.id}
                    className="flex w-full gap-2 py-3 border-b items-center hover:text-accent"
                    onClick={() => select({ id: n.id, edge: false })}
                  >
                    <Icon size={15} className="text-accent" />
                    <span className="truncate">{n.name}</span>
                    <span className="text-xs ml-auto text-muted">{n.kind}</span>
                  </button>
                );
              })}
            </>
          )}
        </aside>
      </div>
      <dialog
        ref={confirmation}
        aria-labelledby="rebuild-title"
        className="max-w-md rounded-2xl bg-panel text-ink p-6 border"
      >
        <h2 id="rebuild-title" className="text-lg font-semibold">
          Rebuild graph evidence?
        </h2>
        <p className="my-4 text-muted">
          Gemini will process up to {jobs?.batch} resources. Each successful
          pass replaces that resource’s existing graph evidence, including
          earlier enrichment. Original resources stay unchanged.
        </p>
        <div className="flex justify-end gap-2">
          <Button
            variant="outline"
            onClick={() => confirmation.current?.close()}
          >
            Cancel
          </Button>
          <Button
            disabled={sending}
            onClick={() => {
              confirmation.current?.close();
              void generate("", true);
            }}
          >
            Rebuild
          </Button>
        </div>
      </dialog>
      {preview && (
        <ResourceDialog
          key={preview.item.id}
          {...preview}
          initial={preview.item.id}
          onClose={() => setPreview(undefined)}
          onSelect={open}
          onChange={() => {
            setPreview(undefined);
            reset();
            refresh((x) => x + 1);
          }}
        />
      )}
    </main>
  );
}
