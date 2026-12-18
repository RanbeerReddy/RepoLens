import React, { useState, useEffect, useCallback, useMemo } from "react";
import {
  ReactFlow,
  Background,
  Controls,
  MiniMap,
  Node,
  Edge,
  Position,
  MarkerType,
  Handle,
  NodeProps,
  useNodesState,
  useEdgesState,
} from "@xyflow/react";
import "@xyflow/react/dist/style.css";
import dagre from "@dagrejs/dagre";
import {
  Search,
  Network,
  RotateCcw,
  ExternalLink,
  GitBranch,
  AlertCircle,
} from "lucide-react";
import { GraphData, GraphNode, Repository } from "../types";
import { getGraphData } from "../services/api";

interface GraphExplorerProps {
  activeRepo: Repository;
  onNavigateToFile?: (filePath: string, startLine?: number, endLine?: number) => void;
  onOpenImpact?: (funcName: string) => void;
}

const NODE_WIDTH = 190;
const NODE_HEIGHT = 64;

const TYPE_STYLES: Record<
  string,
  { border: string; bg: string; badge: string; text: string; miniColor: string }
> = {
  file: {
    border: "border-blue-500/50",
    bg: "bg-slate-900/95",
    badge: "text-blue-400 bg-blue-500/10",
    text: "text-blue-200",
    miniColor: "#3b82f6",
  },
  class: {
    border: "border-purple-500/50",
    bg: "bg-slate-900/95",
    badge: "text-purple-400 bg-purple-500/10",
    text: "text-purple-200",
    miniColor: "#a855f7",
  },
  function: {
    border: "border-emerald-500/50",
    bg: "bg-slate-900/95",
    badge: "text-emerald-400 bg-emerald-500/10",
    text: "text-emerald-200",
    miniColor: "#10b981",
  },
  config: {
    border: "border-amber-500/50",
    bg: "bg-slate-900/95",
    badge: "text-amber-400 bg-amber-500/10",
    text: "text-amber-200",
    miniColor: "#f59e0b",
  },
  doc: {
    border: "border-cyan-500/50",
    bg: "bg-slate-900/95",
    badge: "text-cyan-400 bg-cyan-500/10",
    text: "text-cyan-200",
    miniColor: "#06b6d4",
  },
  text: {
    border: "border-slate-500/50",
    bg: "bg-slate-900/95",
    badge: "text-slate-300 bg-slate-500/15",
    text: "text-slate-200",
    miniColor: "#94a3b8",
  },
};

const EDGE_COLORS: Record<string, string> = {
  CALLS: "#10b981",
  INHERITS: "#a855f7",
  HAS_METHOD: "#6366f1",
  DEFINES: "#475569",
};

const CodeGraphNode: React.FC<NodeProps> = ({ data, selected }) => {
  const nodeData = data as unknown as GraphNode;
  const style = TYPE_STYLES[nodeData.type] || TYPE_STYLES.function;

  return (
    <div
      className={`px-3 py-2 rounded-lg border shadow-lg transition-all w-[190px] ${
        style.bg
      } ${style.border} ${selected ? "ring-2 ring-indigo-400" : ""}`}
    >
      <Handle type="target" position={Position.Left} className="!bg-slate-500 !w-2 !h-2" />
      <div className="flex items-center justify-between gap-1 mb-0.5">
        <span className={`text-[9px] font-bold uppercase px-1.5 py-0.5 rounded ${style.badge}`}>
          {nodeData.type}
        </span>
        {nodeData.start_line ? (
          <span className="text-[9px] font-mono text-slate-500">L{nodeData.start_line}</span>
        ) : null}
      </div>
      <div className={`font-mono text-xs font-semibold truncate ${style.text}`}>
        {nodeData.label}
      </div>
      {nodeData.file_path && (
        <div className="text-[10px] font-mono text-slate-500 truncate mt-0.5">
          {nodeData.file_path}
        </div>
      )}
      <Handle type="source" position={Position.Right} className="!bg-slate-500 !w-2 !h-2" />
    </div>
  );
};

const nodeTypes = { codeNode: CodeGraphNode };

function layoutGraph(
  rawNodes: GraphNode[],
  rawEdges: GraphData["edges"],
  showStructureEdges: boolean
): { nodes: Node[]; edges: Edge[] } {
  const filteredEdges = showStructureEdges
    ? rawEdges
    : rawEdges.filter((e) => e.type === "CALLS" || e.type === "INHERITS");

  const g = new dagre.graphlib.Graph();
  g.setDefaultEdgeLabel(() => ({}));
  g.setGraph({ rankdir: "LR", nodesep: 36, ranksep: 80 });

  for (const n of rawNodes) {
    g.setNode(n.id, { width: NODE_WIDTH, height: NODE_HEIGHT });
  }
  for (const e of filteredEdges) {
    if (g.hasNode(e.source) && g.hasNode(e.target)) {
      g.setEdge(e.source, e.target);
    }
  }

  dagre.layout(g);

  const flowNodes: Node[] = rawNodes.map((n) => {
    const pos = g.node(n.id) || { x: 0, y: 0 };
    return {
      id: n.id,
      type: "codeNode",
      position: { x: pos.x - NODE_WIDTH / 2, y: pos.y - NODE_HEIGHT / 2 },
      data: n as unknown as Record<string, unknown>,
    };
  });

  const flowEdges: Edge[] = filteredEdges.map((e, idx) => {
    const color = EDGE_COLORS[e.type] || "#64748b";
    return {
      id: `${e.source}->${e.target}:${e.type}:${idx}`,
      source: e.source,
      target: e.target,
      label: e.type,
      animated: e.type === "CALLS",
      style: {
        stroke: color,
        strokeWidth: e.type === "CALLS" ? 1.8 : 1.2,
        strokeDasharray: e.type === "INHERITS" ? "5,4" : undefined,
      },
      labelStyle: { fill: "#94a3b8", fontSize: 9, fontFamily: "JetBrains Mono, monospace" },
      labelBgStyle: { fill: "#0b0f19", fillOpacity: 0.85 },
      markerEnd: {
        type: MarkerType.ArrowClosed,
        color,
        width: 14,
        height: 14,
      },
    };
  });

  return { nodes: flowNodes, edges: flowEdges };
}

export const GraphExplorer: React.FC<GraphExplorerProps> = ({
  activeRepo,
  onNavigateToFile,
  onOpenImpact,
}) => {
  const [rawGraph, setRawGraph] = useState<GraphData>({ nodes: [], edges: [] });
  const [nodes, setNodes, onNodesChange] = useNodesState<Node>([]);
  const [edges, setEdges, onEdgesChange] = useEdgesState<Edge>([]);
  const [focusQuery, setFocusQuery] = useState("");
  const [limit, setLimit] = useState(80);
  const [showStructureEdges, setShowStructureEdges] = useState(true);
  const [selectedNode, setSelectedNode] = useState<GraphNode | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const fetchGraph = useCallback(
    (focus?: string, maxNodes = limit) => {
      setLoading(true);
      setError(null);
      getGraphData(activeRepo.id, focus, maxNodes)
        .then((data) => {
          setRawGraph(data);
          setSelectedNode(null);
        })
        .catch((err: any) => {
          setError(err.message || "Failed to load graph data");
          setRawGraph({ nodes: [], edges: [] });
        })
        .finally(() => setLoading(false));
    },
    [activeRepo.id, limit]
  );

  useEffect(() => {
    fetchGraph(undefined, limit);
  }, [activeRepo.id, limit]);

  useEffect(() => {
    const laidOut = layoutGraph(rawGraph.nodes, rawGraph.edges, showStructureEdges);
    setNodes(laidOut.nodes);
    setEdges(laidOut.edges);
  }, [rawGraph, showStructureEdges, setNodes, setEdges]);

  const handleSearch = (e: React.FormEvent) => {
    e.preventDefault();
    fetchGraph(focusQuery.trim() || undefined, limit);
  };

  const handleReset = () => {
    setFocusQuery("");
    fetchGraph(undefined, limit);
  };

  const connectedEdges = useMemo(() => {
    if (!selectedNode) return [];
    return rawGraph.edges.filter(
      (e) => e.source === selectedNode.id || e.target === selectedNode.id
    );
  }, [rawGraph.edges, selectedNode]);

  const nodeById = useMemo(() => {
    const map = new Map<string, GraphNode>();
    for (const n of rawGraph.nodes) map.set(n.id, n);
    return map;
  }, [rawGraph.nodes]);

  return (
    <div className="h-[calc(100vh-112px)] flex flex-col overflow-hidden bg-[#0b0f19]">
      {/* Top Search & Filter Bar */}
      <div className="h-14 border-b border-slate-800 bg-[#0d1322] px-6 flex items-center justify-between gap-4 shrink-0">
        <form onSubmit={handleSearch} className="flex items-center space-x-2.5">
          <div className="relative w-64">
            <Search className="h-3.5 w-3.5 absolute left-3 top-2.5 text-slate-500" />
            <input
              type="text"
              placeholder="Focus symbol or file..."
              value={focusQuery}
              onChange={(e) => setFocusQuery(e.target.value)}
              className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
            />
          </div>
          <button
            type="submit"
            className="px-3.5 py-1.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-semibold shadow transition-all"
          >
            Focus
          </button>
          <button
            type="button"
            onClick={handleReset}
            title="Reset graph view"
            className="px-2.5 py-1.5 bg-slate-900 hover:bg-slate-800 border border-slate-800 text-slate-300 rounded-lg text-xs flex items-center space-x-1"
          >
            <RotateCcw className="h-3.5 w-3.5" />
            <span>Reset</span>
          </button>
        </form>

        <div className="flex items-center space-x-4 text-xs">
          <label className="flex items-center space-x-1.5 text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              checked={showStructureEdges}
              onChange={(e) => setShowStructureEdges(e.target.checked)}
              className="rounded border-slate-700 bg-slate-900 text-indigo-600"
            />
            <span>Include DEFINES / HAS_METHOD</span>
          </label>

          <select
            value={limit}
            onChange={(e) => setLimit(Number(e.target.value))}
            className="bg-slate-900 border border-slate-800 rounded-md px-2 py-1 text-xs text-slate-300"
          >
            <option value={40}>40 nodes</option>
            <option value={80}>80 nodes</option>
            <option value={150}>150 nodes</option>
          </select>

          <div className="hidden md:flex items-center space-x-3 border-l border-slate-800 pl-4">
            <span className="flex items-center space-x-1 text-blue-400">
              <span className="h-2.5 w-2.5 rounded-full bg-blue-500 inline-block" />
              <span>File</span>
            </span>
            <span className="flex items-center space-x-1 text-purple-400">
              <span className="h-2.5 w-2.5 rounded-full bg-purple-500 inline-block" />
              <span>Class</span>
            </span>
            <span className="flex items-center space-x-1 text-emerald-400">
              <span className="h-2.5 w-2.5 rounded-full bg-emerald-500 inline-block" />
              <span>Function</span>
            </span>
            <span className="flex items-center space-x-1 text-amber-400">
              <span className="h-2.5 w-2.5 rounded-full bg-amber-500 inline-block" />
              <span>Config</span>
            </span>
            <span className="flex items-center space-x-1 text-cyan-400">
              <span className="h-2.5 w-2.5 rounded-full bg-cyan-500 inline-block" />
              <span>Doc</span>
            </span>
          </div>
        </div>
      </div>

      {/* Main Canvas Area */}
      <div className="flex-1 flex overflow-hidden relative">
        <div className="flex-1 relative">
          {error ? (
            <div className="m-6 p-4 bg-red-500/10 border border-red-500/20 rounded-xl text-xs text-red-400 flex items-center space-x-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : loading ? (
            <div className="h-full flex items-center justify-center text-slate-500 text-sm">
              Rendering dependency graph...
            </div>
          ) : rawGraph.nodes.length === 0 ? (
            <div className="h-full flex flex-col items-center justify-center text-slate-500 text-sm text-center p-6">
              <Network className="h-10 w-10 mb-2 opacity-50" />
              <span>No matching graph nodes. Try resetting the filter or ingesting the repository.</span>
            </div>
          ) : (
            <ReactFlow
              nodes={nodes}
              edges={edges}
              nodeTypes={nodeTypes}
              onNodesChange={onNodesChange}
              onEdgesChange={onEdgesChange}
              onNodeClick={(_, node) => setSelectedNode(node.data as unknown as GraphNode)}
              fitView
              fitViewOptions={{ padding: 0.2 }}
              minZoom={0.15}
              maxZoom={2}
            >
              <Background color="#1e293b" gap={20} />
              <Controls className="!bg-slate-900 !border-slate-800" />
              <MiniMap
                nodeColor={(n) => {
                  const t = (n.data as unknown as GraphNode)?.type || "function";
                  return TYPE_STYLES[t]?.miniColor || "#10b981";
                }}
                maskColor="rgba(11, 15, 25, 0.75)"
                className="!bg-slate-900 !border !border-slate-800"
              />
            </ReactFlow>
          )}
        </div>

        {/* Selected Node Inspector Drawer */}
        {selectedNode && (
          <div className="w-80 border-l border-slate-800 bg-[#0d1322] p-5 shrink-0 overflow-y-auto">
            <div className="flex items-center justify-between mb-3">
              <span className="text-[10px] font-bold uppercase tracking-wider px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300">
                {selectedNode.type}
              </span>
              <button
                onClick={() => setSelectedNode(null)}
                className="text-xs text-slate-500 hover:text-slate-200"
              >
                Close
              </button>
            </div>

            <h3 className="text-sm font-bold font-mono text-white mb-3 break-all">
              {selectedNode.label}
            </h3>

            <div className="space-y-3 text-xs">
              {selectedNode.qualified_name && (
                <div>
                  <span className="text-slate-500 block">Qualified Name:</span>
                  <span className="font-mono text-slate-300 break-all">
                    {selectedNode.qualified_name}
                  </span>
                </div>
              )}
              {selectedNode.file_path && (
                <div>
                  <span className="text-slate-500 block">File:</span>
                  <span className="font-mono text-slate-300 break-all">
                    {selectedNode.file_path}
                    {selectedNode.start_line ? `:${selectedNode.start_line}` : ""}
                  </span>
                </div>
              )}

              <div className="flex flex-wrap gap-2 pt-1">
                {selectedNode.file_path && onNavigateToFile && (
                  <button
                    onClick={() =>
                      onNavigateToFile(
                        selectedNode.file_path!,
                        selectedNode.start_line || undefined,
                        selectedNode.end_line || undefined
                      )
                    }
                    className="flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-indigo-300 text-[11px] font-semibold"
                  >
                    <ExternalLink className="h-3 w-3" />
                    <span>Open File</span>
                  </button>
                )}
                {selectedNode.type === "function" && onOpenImpact && (
                  <button
                    onClick={() =>
                      onOpenImpact(
                        selectedNode.qualified_name || selectedNode.label.replace(/\(\)$/, "")
                      )
                    }
                    className="flex items-center space-x-1 px-2.5 py-1.5 rounded-lg bg-indigo-600 hover:bg-indigo-500 text-white text-[11px] font-semibold"
                  >
                    <GitBranch className="h-3 w-3" />
                    <span>Impact Analysis</span>
                  </button>
                )}
              </div>

              <div className="pt-4 border-t border-slate-800">
                <span className="text-slate-400 font-semibold block mb-2">
                  Connected Relationships ({connectedEdges.length}):
                </span>
                {connectedEdges.length === 0 ? (
                  <div className="text-slate-500 italic">No connected edges in current view.</div>
                ) : (
                  <div className="space-y-1.5 font-mono text-[11px]">
                    {connectedEdges.map((e, idx) => {
                      const isOutgoing = e.source === selectedNode.id;
                      const otherId = isOutgoing ? e.target : e.source;
                      const otherNode = nodeById.get(otherId);
                      return (
                        <button
                          key={idx}
                          onClick={() => otherNode && setSelectedNode(otherNode)}
                          className="w-full text-left p-2 bg-slate-900 hover:bg-slate-800 rounded border border-slate-800 text-slate-300 transition-colors"
                        >
                          <span className="text-indigo-400 font-semibold">{e.type}</span>{" "}
                          <span className="text-slate-500">{isOutgoing ? "->" : "<-"}</span>{" "}
                          <span className="text-slate-200">{otherNode?.label || otherId}</span>
                        </button>
                      );
                    })}
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
