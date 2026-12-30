import {
  ReactFlow,
  Background,
  Controls,
  MarkerType,
  Position,
  useNodesState,
  type Node,
} from "@xyflow/react";
import { graphlib, layout } from "@dagrejs/dagre";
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
  // Pack disconnected subgraphs in rows so isolated terms cannot stretch a rank.
  const all = new graphlib.Graph();
  data.nodes.forEach((n) => all.setNode(n.id));
  data.edges.forEach((e) => all.setEdge(e.source, e.target));
  const components = graphlib.alg
    .components(all)
    .sort((a, b) => b.length - a.length);
  const positions = new Map<string, { x: number; y: number }>();
  let x = 0,
    y = 0,
    row = 0;
  const width =
    typeof window !== "undefined" && window.innerWidth < 650 ? 500 : 1000;
  for (const part of components) {
    const g = new graphlib.Graph()
      .setGraph({ rankdir: "TB", nodesep: 32, ranksep: 88 })
      .setDefaultEdgeLabel(() => ({}));
    part.forEach((id) => g.setNode(id, { width: 210, height: 82 }));
    for (const e of data.edges)
      if (g.hasNode(e.source)) g.setEdge(e.source, e.target);
    layout(g);
    const w = g.graph().width ?? 210,
      h = g.graph().height ?? 82;
    if (x > 0 && x + w > width) {
      x = 0;
      y += row + 40;
      row = 0;
    }
    for (const id of part) {
      const p = g.node(id);
      positions.set(id, { x: x + p.x - 105, y: y + p.y - 41 });
    }
    x += w + 40;
    row = Math.max(row, h);
  }
  return data.nodes.map((n) => {
    const Icon = symbols[n.kind],
      position = positions.get(n.id)!;
    return {
      id: n.id,
      position,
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
            <div className="font-medium text-[15px] leading-5 line-clamp-2 wrap-anywhere">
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
  const related = new Set<string>();
  const edges = data.edges.map((e) => {
    const focus =
      pick &&
      (pick.edge ? e.id === pick.id : [e.source, e.target].includes(pick.id));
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
        opacity: pick && !focus ? 0.32 : 1,
      },
      markerEnd: { type: MarkerType.ArrowClosed, color },
    };
  });
  return (
    <ReactFlow
      nodes={nodes.map((n) => ({
        ...n,
        className:
          pick?.id === n.id
            ? "chosen"
            : related.has(n.id)
              ? "neighbor"
              : pick
                ? "quiet"
                : "",
      }))}
      edges={edges}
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
      maxZoom={2}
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
