import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  Position,
  useNodesState,
  type Node,
} from "@xyflow/react";

import { useState } from "react";
import {
  Box,
  Braces,
  Building,
  CalendarDays,
  CircleDot,
  Layers,
  UserRound,
  Wrench,
} from "lucide-react";
import "@xyflow/react/dist/style.css";
import "./graph.css";

export const symbols = {
  concept: CircleDot,
  person: UserRound,
  organization: Building,
  topic: Layers,
  technology: Braces,
  method: Box,
  tool: Wrench,
  event: CalendarDays,
};
export type Entity = { id: string; name: string; kind: keyof typeof symbols };
type Link = { id: string; source: string; target: string; kind: string };
export type MapData = {
  nodes: Entity[];
  edges: Link[];
  more: boolean;
  clipped: boolean;
};
export type Picked = { id: string; edge: boolean };
export const human = (s: string) => s.replaceAll("_", " ").toLowerCase();

function arrange(data: MapData) {
  // Relax a deterministic spiral in aspect-corrected units. No animation loop.
  const degree = new Map<string, number>();
  for (const e of data.edges)
    for (const id of [e.source, e.target])
      degree.set(id, (degree.get(id) ?? 0) + 1);
  const sorted = [...data.nodes].sort(
    (a, b) => (degree.get(b.id) ?? 0) - (degree.get(a.id) ?? 0),
  );
  const points = sorted.map((n, i) => ({
    id: n.id,
    x: Math.sqrt(i) * Math.cos(i * 2.4),
    y: Math.sqrt(i) * Math.sin(i * 2.4),
  }));
  const positions = new Map(points.map((p) => [p.id, p]));
  const mobile = typeof window !== "undefined" && window.innerWidth < 650;
  for (let step = 0; step < 180; step++) {
    const cooling = Math.max(0, 1 - step / 145);
    for (const p of points) {
      p.x *= 1 - (mobile ? 0.03 : 0.012) * cooling;
      p.y *= 1 - 0.015 * cooling;
    }
    for (const e of data.edges) {
      const a = positions.get(e.source),
        b = positions.get(e.target);
      if (!a || !b) continue;
      const dx = b.x - a.x,
        dy = b.y - a.y;
      const pull =
        0.16 * cooling * (1 - 1.55 / Math.max(0.01, Math.hypot(dx, dy)));
      a.x += dx * pull;
      b.x -= dx * pull;
      a.y += dy * pull;
      b.y -= dy * pull;
    }
    for (const [i, p] of points.entries())
      for (const q of points.slice(i + 1)) {
        const dx = q.x - p.x,
          dy = q.y - p.y;
        const d = Math.hypot(dx, dy) || 0.001;
        const repel =
          (Math.max(0, 1.14 - d) * 0.51) / d + (0.018 * cooling) / (d * d);
        p.x -= dx * repel;
        p.y -= dy * repel;
        q.x += dx * repel;
        q.y += dy * repel;
      }
  }
  return data.nodes.map((n) => {
    const Icon = symbols[n.kind],
      point = positions.get(n.id)!;
    const boost = Math.min(4, degree.get(n.id) ?? 0);
    return {
      id: n.id,
      position: { x: point.x * 230, y: point.y * 142 },
      style: { width: 180 + boost * 7, height: 76 + boost * 3 },
      targetPosition: Position.Top,
      sourcePosition: Position.Bottom,
      ariaLabel: n.name + " " + n.kind,
      data: {
        label: (
          <div title={n.name}>
            <div className="flex items-center gap-2 text-xs capitalize text-muted mb-1">
              <Icon size={14} className="text-accent" />
              {n.kind}
            </div>
            <div className="font-medium text-sm leading-5 line-clamp-2 wrap-anywhere">
              {n.name}
            </div>
          </div>
        ),
      },
    };
  });
}

export default function Canvas({
  data,
  pick,
  select,
}: {
  data: MapData;
  pick?: Picked;
  select: (p?: Picked) => void;
}) {
  const [initial] = useState(() => arrange(data));
  const [nodes, , change] = useNodesState<Node>(initial);
  const [hover, setHover] = useState<string>();
  const active = hover ? { id: hover, edge: false } : pick;
  const related = new Set<string>();
  const edges = data.edges.map((e) => {
    const focus =
      active &&
      (active.edge
        ? e.id === active.id
        : [e.source, e.target].includes(active.id));
    if (focus) {
      related.add(e.source);
      related.add(e.target);
    }
    const color = focus ? "#62d5a5" : "#67736f";
    return {
      ...e,
      ariaLabel: human(e.kind),
      label: human(e.kind),
      labelStyle: { fill: focus ? "#88e2bd" : "#d4dad8", fontSize: 13 },
      labelBgStyle: { fill: "#171b1a" },
      labelBgBorderRadius: 5,
      style: {
        stroke: color,
        strokeWidth: focus ? 2.3 : 1.5,
        opacity: active && !focus ? 0.32 : 1,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });
  return (
    <ReactFlow
      nodes={nodes.map((n) => ({
        ...n,
        className:
          active?.id === n.id
            ? "chosen"
            : related.has(n.id)
              ? "neighbor"
              : active
                ? "quiet"
                : "",
      }))}
      edges={edges}
      onNodeMouseEnter={(_, n) => setHover(n.id)}
      onNodeMouseLeave={() => setHover(undefined)}
      onNodesChange={change}
      onNodeClick={(_, n) => select({ id: n.id, edge: false })}
      onEdgeClick={(_, e) => select({ id: e.id, edge: true })}
      onPaneClick={() => select()}
      onNodeDoubleClick={(_, n) => select({ id: n.id, edge: false })}
      fitView
      fitViewOptions={{
        padding: { top: 68, bottom: 40, left: 58, right: 24 },
        maxZoom: 1.12,
      }}
      nodesConnectable={false}
      minZoom={0.15}
      maxZoom={2.8}
      deleteKeyCode={null}
      className="dark"
      zoomOnDoubleClick={false}
    >
      <Background gap={22} size={1.3} color="#343939" />
      <Controls
        showInteractive={false}
        fitViewOptions={{
          padding: { top: 68, bottom: 40, left: 58, right: 24 },
          maxZoom: 1.12,
        }}
      />
    </ReactFlow>
  );
}
