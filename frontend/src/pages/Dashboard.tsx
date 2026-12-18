import React, { useState } from "react";
import {
  FileCode,
  Code2,
  Boxes,
  Layers,
  Play,
  CheckCircle2,
  FolderOpen,
  RefreshCw,
  AlertCircle,
  FolderGit2,
  Trash2,
  Search,
  MessageSquare,
  Plus,
  ExternalLink,
} from "lucide-react";
import { Repository, SearchResult } from "../types";
import { deleteRepository, ingestRepository, searchCode } from "../services/api";

interface DashboardProps {
  activeRepo: Repository | null;
  repositories: Repository[];
  onSelectRepo: (repo: Repository) => void;
  onRefreshRepos: () => Promise<void>;
  onOpenRegister: () => void;
  onNavigateToTab: (tab: "explorer" | "graph" | "chat" | "impact") => void;
  onNavigateToFile: (filePath: string, startLine?: number, endLine?: number) => void;
}

export const Dashboard: React.FC<DashboardProps> = ({
  activeRepo,
  repositories,
  onSelectRepo,
  onRefreshRepos,
  onOpenRegister,
  onNavigateToTab,
  onNavigateToFile,
}) => {
  const [ingesting, setIngesting] = useState(false);
  const [deleting, setDeleting] = useState(false);
  const [ingestStats, setIngestStats] = useState<any | null>(null);
  const [error, setError] = useState<string | null>(null);

  const [searchQuery, setSearchQuery] = useState("");
  const [searching, setSearching] = useState(false);
  const [searchResults, setSearchResults] = useState<SearchResult[] | null>(null);

  const handleIngest = async () => {
    if (!activeRepo) return;
    setIngesting(true);
    setError(null);
    setIngestStats(null);
    try {
      const res = await ingestRepository(activeRepo.id);
      setIngestStats(res.stats);
      await onRefreshRepos();
    } catch (err: any) {
      setError(err.message || "Ingestion failed");
    } finally {
      setIngesting(false);
    }
  };

  const handleDelete = async (repoId: string) => {
    setDeleting(true);
    setError(null);
    try {
      await deleteRepository(repoId);
      setIngestStats(null);
      setSearchResults(null);
      await onRefreshRepos();
    } catch (err: any) {
      setError(err.message || "Failed to delete repository");
    } finally {
      setDeleting(false);
    }
  };

  const handleSearch = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!activeRepo || !searchQuery.trim()) return;
    setSearching(true);
    setError(null);
    try {
      const results = await searchCode(activeRepo.id, searchQuery.trim(), 6);
      setSearchResults(results);
    } catch (err: any) {
      setError(err.message || "Hybrid search failed");
    } finally {
      setSearching(false);
    }
  };

  if (!activeRepo) {
    return (
      <div className="p-12 text-center max-w-lg mx-auto mt-10 glass-panel rounded-2xl">
        <FolderOpen className="h-12 w-12 text-indigo-400 mx-auto mb-4" />
        <h2 className="text-lg font-bold text-slate-100">Welcome to RepoLens</h2>
        <p className="text-xs text-slate-400 mt-2 mb-6 leading-relaxed">
          Register a Python repository from a local path, Git URL, or .zip archive to inspect its AST, explore the interactive dependency graph, run blast-radius impact analysis, and ask grounded questions.
        </p>
        <button
          onClick={onOpenRegister}
          className="inline-flex items-center space-x-2 px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 text-white rounded-lg text-xs font-semibold shadow-lg shadow-indigo-600/25 transition-all active:scale-95"
        >
          <Plus className="h-4 w-4" />
          <span>Register First Repository</span>
        </button>
      </div>
    );
  }

  const statCards = [
    { label: "Python Files", value: activeRepo.total_files, icon: FileCode, color: "text-blue-400" },
    {
      label: "Functions & Methods",
      value: activeRepo.total_functions,
      icon: Code2,
      color: "text-emerald-400",
    },
    { label: "Classes Defined", value: activeRepo.total_classes, icon: Boxes, color: "text-purple-400" },
    { label: "Total Code Lines", value: activeRepo.total_lines, icon: Layers, color: "text-amber-400" },
  ];

  return (
    <div className="p-8 max-w-7xl mx-auto space-y-8">
      {/* Header Banner */}
      <div className="glass-panel rounded-xl p-6 flex flex-col md:flex-row md:items-center justify-between gap-4">
        <div>
          <div className="flex items-center space-x-3">
            <h1 className="text-xl font-bold text-white">{activeRepo.name}</h1>
            <span
              className={`px-2.5 py-0.5 rounded-full text-xs font-semibold uppercase tracking-wider ${
                activeRepo.status === "indexed"
                  ? "bg-emerald-500/10 text-emerald-400 border border-emerald-500/20"
                  : activeRepo.status === "failed"
                  ? "bg-red-500/10 text-red-400 border border-red-500/20"
                  : "bg-amber-500/10 text-amber-400 border border-amber-500/20"
              }`}
            >
              {activeRepo.status}
            </span>
          </div>
          <p className="text-xs font-mono text-slate-400 mt-1.5 flex items-center space-x-1.5">
            <FolderOpen className="h-3.5 w-3.5 shrink-0" />
            <span className="break-all">{activeRepo.root_path}</span>
          </p>
        </div>

        <div className="flex items-center space-x-3">
          <button
            onClick={handleIngest}
            disabled={ingesting || deleting}
            className="flex items-center space-x-2 px-5 py-2.5 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold shadow-lg shadow-indigo-600/25 transition-all active:scale-95"
          >
            {ingesting ? (
              <>
                <RefreshCw className="h-4 w-4 animate-spin" />
                <span>Parsing & Indexing...</span>
              </>
            ) : (
              <>
                <Play className="h-4 w-4 fill-white" />
                <span>
                  {activeRepo.status === "indexed" ? "Re-index Codebase" : "Ingest & Build Graph"}
                </span>
              </>
            )}
          </button>

          <button
            onClick={() => handleDelete(activeRepo.id)}
            disabled={ingesting || deleting}
            title="Remove repository"
            className="flex items-center space-x-1.5 px-3 py-2.5 bg-slate-900 hover:bg-red-950/50 border border-slate-800 hover:border-red-500/30 text-slate-400 hover:text-red-300 rounded-lg text-xs font-semibold transition-all"
          >
            <Trash2 className="h-4 w-4" />
            <span>Delete</span>
          </button>
        </div>
      </div>

      {error && (
        <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-xl text-xs text-red-400 flex items-center space-x-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {ingestStats && (
        <div className="p-4 bg-emerald-500/10 border border-emerald-500/20 rounded-xl text-xs text-emerald-300 flex flex-col sm:flex-row sm:items-center justify-between gap-2">
          <div className="flex items-center space-x-2">
            <CheckCircle2 className="h-4 w-4 text-emerald-400 shrink-0" />
            <span>
              Indexed {ingestStats.files || activeRepo.total_files} files,{" "}
              {ingestStats.functions || activeRepo.total_functions} functions,{" "}
              {ingestStats.calls || 0} call edges
              {ingestStats.embeddings_available
                ? `, and ${ingestStats.embedded_functions} semantic embeddings`
                : " (semantic embeddings skipped)"}
              {ingestStats.neo4j_online ? " into Neo4j." : " (local persistent store)."}
            </span>
          </div>
          <div className="flex items-center space-x-3 shrink-0">
            <button
              onClick={() => onNavigateToTab("explorer")}
              className="text-xs font-semibold underline hover:text-white"
            >
              Explore Code
            </button>
            <span>•</span>
            <button
              onClick={() => onNavigateToTab("graph")}
              className="text-xs font-semibold underline hover:text-white"
            >
              View Graph
            </button>
          </div>
        </div>
      )}

      {/* Metrics Grid */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {statCards.map((stat, idx) => {
          const Icon = stat.icon;
          return (
            <div key={idx} className="glass-panel p-5 rounded-xl flex items-center space-x-4">
              <div className={`p-3 rounded-lg bg-slate-800/80 ${stat.color}`}>
                <Icon className="h-6 w-6" />
              </div>
              <div>
                <span className="text-2xl font-bold text-white block">
                  {stat.value.toLocaleString()}
                </span>
                <span className="text-xs text-slate-400 font-medium">{stat.label}</span>
              </div>
            </div>
          );
        })}
      </div>

      {/* Hybrid Code Search */}
      <div className="glass-panel p-6 rounded-xl space-y-4">
        <div className="flex items-center justify-between">
          <div>
            <h3 className="text-sm font-bold text-white flex items-center space-x-2">
              <Search className="h-4 w-4 text-indigo-400" />
              <span>Hybrid Code Search</span>
            </h3>
            <p className="text-xs text-slate-400 mt-0.5">
              Search symbols by intent, identifier name, and call-graph relevance.
            </p>
          </div>
        </div>

        <form onSubmit={handleSearch} className="flex items-center space-x-3">
          <input
            type="text"
            placeholder="Search functions, workflows, or identifiers (e.g. authenticate_user, Neo4jClient)..."
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            className="flex-1 bg-slate-950 border border-slate-800 rounded-lg px-4 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
          />
          <button
            type="submit"
            disabled={searching || !searchQuery.trim()}
            className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold transition-all"
          >
            {searching ? "Searching..." : "Search"}
          </button>
        </form>

        {searchResults && (
          <div className="space-y-2 pt-2">
            {searchResults.length === 0 ? (
              <div className="text-xs text-slate-500 italic">
                No matching symbols found. Try ingesting the repository first or using different keywords.
              </div>
            ) : (
              searchResults.map((hit) => (
                <div
                  key={hit.id}
                  onClick={() => onNavigateToFile(hit.file_path, hit.start_line, hit.end_line)}
                  className="p-3.5 rounded-lg bg-slate-900/70 border border-slate-800 hover:border-indigo-500/40 cursor-pointer transition-all"
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center space-x-2 min-w-0">
                      <span className="font-mono text-xs font-bold text-emerald-300 truncate">
                        {hit.qualified_name}
                      </span>
                      <span className="text-[11px] font-mono text-indigo-400 flex items-center space-x-1 shrink-0">
                        <span>
                          {hit.file_path}:{hit.start_line}-{hit.end_line}
                        </span>
                        <ExternalLink className="h-3 w-3" />
                      </span>
                    </div>
                    <span className="text-[11px] font-semibold px-2 py-0.5 rounded bg-indigo-500/15 text-indigo-300 shrink-0">
                      Score: {(hit.final_score * 100).toFixed(0)}%
                    </span>
                  </div>
                  <div className="text-[11px] font-mono text-slate-400 mt-1 truncate">
                    {hit.signature}
                  </div>
                  {hit.reasons.length > 0 && (
                    <div className="flex flex-wrap gap-1.5 mt-2">
                      {hit.reasons.map((r, i) => (
                        <span
                          key={i}
                          className="text-[10px] px-2 py-0.5 rounded bg-slate-800 text-slate-300"
                        >
                          {r}
                        </span>
                      ))}
                    </div>
                  )}
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Quick Access Actions */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        <div
          onClick={() => onNavigateToTab("explorer")}
          className="glass-panel glass-panel-hover p-5 rounded-xl cursor-pointer transition-all group"
        >
          <Code2 className="h-6 w-6 text-indigo-400 mb-3 group-hover:scale-110 transition-transform" />
          <h3 className="text-sm font-bold text-white mb-1">Code Explorer</h3>
          <p className="text-xs text-slate-400">
            Browse folder trees, AST symbols, signatures, and highlighted source lines.
          </p>
        </div>

        <div
          onClick={() => onNavigateToTab("graph")}
          className="glass-panel glass-panel-hover p-5 rounded-xl cursor-pointer transition-all group"
        >
          <Boxes className="h-6 w-6 text-purple-400 mb-3 group-hover:scale-110 transition-transform" />
          <h3 className="text-sm font-bold text-white mb-1">Knowledge Graph</h3>
          <p className="text-xs text-slate-400">
            Interactive React Flow visualization of calls, classes, and file definitions.
          </p>
        </div>

        <div
          onClick={() => onNavigateToTab("chat")}
          className="glass-panel glass-panel-hover p-5 rounded-xl cursor-pointer transition-all group"
        >
          <MessageSquare className="h-6 w-6 text-sky-400 mb-3 group-hover:scale-110 transition-transform" />
          <h3 className="text-sm font-bold text-white mb-1">AI Codebase Chat</h3>
          <p className="text-xs text-slate-400">
            Ask architecture questions grounded in hybrid retrieval and exact citations.
          </p>
        </div>

        <div
          onClick={() => onNavigateToTab("impact")}
          className="glass-panel glass-panel-hover p-5 rounded-xl cursor-pointer transition-all group"
        >
          <Layers className="h-6 w-6 text-emerald-400 mb-3 group-hover:scale-110 transition-transform" />
          <h3 className="text-sm font-bold text-white mb-1">Impact Analysis</h3>
          <p className="text-xs text-slate-400">
            Trace upstream callers and test suites before modifying a function.
          </p>
        </div>
      </div>

      {/* Registered Repositories List */}
      <div className="glass-panel p-6 rounded-xl space-y-3">
        <h3 className="text-xs font-bold text-slate-400 uppercase tracking-wider flex items-center space-x-1.5">
          <FolderGit2 className="h-4 w-4 text-indigo-400" />
          <span>Registered Repositories ({repositories.length})</span>
        </h3>
        <div className="space-y-2">
          {repositories.map((repo) => (
            <div
              key={repo.id}
              onClick={() => onSelectRepo(repo)}
              className={`p-3 rounded-lg border flex items-center justify-between cursor-pointer transition-colors ${
                repo.id === activeRepo.id
                  ? "bg-indigo-950/40 border-indigo-500/40 text-white"
                  : "bg-slate-900/60 border-slate-800 text-slate-300 hover:border-slate-700"
              }`}
            >
              <div className="min-w-0 pr-4">
                <span className="font-bold text-xs">{repo.name}</span>
                <span className="text-[11px] text-slate-500 block font-mono truncate">
                  {repo.root_path}
                </span>
              </div>
              <div className="text-right text-[11px] text-slate-400 shrink-0">
                <span>
                  {repo.total_files} files • {repo.total_functions} functions
                </span>
              </div>
            </div>
          ))}
        </div>
      </div>
    </div>
  );
};
