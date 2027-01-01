import React, { useState, useEffect, useMemo } from "react";
import {
  GitBranch,
  FileCode,
  ArrowRight,
  Search,
  AlertCircle,
} from "lucide-react";
import { ImpactReport, Repository, SymbolItem } from "../types";
import { analyzeImpact, listSymbols } from "../services/api";

interface ImpactViewProps {
  activeRepo: Repository;
  initialFunction?: string;
  onNavigateToFile?: (filePath: string, startLine?: number, endLine?: number) => void;
}

export const ImpactView: React.FC<ImpactViewProps> = ({
  activeRepo,
  initialFunction,
  onNavigateToFile,
}) => {
  const [functionName, setFunctionName] = useState(initialFunction || "");
  const [commitLimit, setCommitLimit] = useState(50);
  const [symbols, setSymbols] = useState<SymbolItem[]>([]);
  const [showSuggestions, setShowSuggestions] = useState(false);
  const [report, setReport] = useState<ImpactReport | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const runAnalysis = async (target: string, commits = commitLimit) => {
    const clean = target.trim();
    if (!clean) return;
    setLoading(true);
    setError(null);
    try {
      const res = await analyzeImpact(activeRepo.id, clean, commits);
      setReport(res);
    } catch (err: any) {
      setError(err.message || "Impact analysis failed");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    listSymbols(activeRepo.id)
      .then((res) => setSymbols(res.filter((s) => s.kind !== "class")))
      .catch(() => setSymbols([]));
  }, [activeRepo.id]);

  useEffect(() => {
    if (initialFunction) {
      setFunctionName(initialFunction);
      runAnalysis(initialFunction);
    }
  }, [initialFunction, activeRepo.id]);

  const matchingSymbols = useMemo(() => {
    const q = functionName.trim().toLowerCase();
    if (!q) return symbols.slice(0, 8);
    return symbols
      .filter(
        (s) =>
          s.name.toLowerCase().includes(q) || s.qualified_name.toLowerCase().includes(q)
      )
      .slice(0, 8);
  }, [symbols, functionName]);

  const handleAnalyze = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    setShowSuggestions(false);
    await runAnalysis(functionName);
  };

  return (
    <div className="h-[calc(100vh-112px)] overflow-y-auto p-8 max-w-5xl mx-auto space-y-6">
      {/* Header and Input */}
      <div className="glass-panel p-6 rounded-xl space-y-4">
        <div>
          <h2 className="text-lg font-bold text-white flex items-center space-x-2">
            <GitBranch className="h-5 w-5 text-indigo-400" />
            <span>Change Impact Blast-Radius Analysis</span>
          </h2>
          <p className="text-xs text-slate-400 mt-1">
            Identify direct callers, transitive dependents, callees, and potentially affected test suites before modifying code.
          </p>
        </div>

        <form onSubmit={handleAnalyze} className="flex items-center space-x-3 relative">
          <div className="relative flex-1">
            <Search className="h-4 w-4 absolute left-3 top-2.5 text-slate-500" />
            <input
              type="text"
              placeholder="Select or enter function name (e.g. authenticate_user, ping)..."
              value={functionName}
              onFocus={() => setShowSuggestions(true)}
              onBlur={() => setTimeout(() => setShowSuggestions(false), 150)}
              onChange={(e) => {
                setFunctionName(e.target.value);
                setShowSuggestions(true);
              }}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg pl-9 pr-3 py-2 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono"
            />
            {showSuggestions && matchingSymbols.length > 0 && (
              <div className="absolute left-0 right-0 top-10 z-30 bg-slate-900 border border-slate-700 rounded-lg shadow-2xl max-h-60 overflow-y-auto">
                {matchingSymbols.map((sym) => (
                  <button
                    type="button"
                    key={sym.id}
                    onMouseDown={() => {
                      setFunctionName(sym.qualified_name);
                      setShowSuggestions(false);
                      runAnalysis(sym.qualified_name);
                    }}
                    className="w-full text-left px-3 py-2 hover:bg-slate-800 flex items-center justify-between text-xs border-b border-slate-800/60 last:border-b-0"
                  >
                    <span className="font-mono text-emerald-300 font-semibold truncate">
                      {sym.qualified_name}
                    </span>
                    <span className="text-[10px] font-mono text-slate-500 ml-2 shrink-0">
                      {sym.file_path}:{sym.start_line}
                    </span>
                  </button>
                ))}
              </div>
            )}
          </div>
          <select
            value={commitLimit}
            onChange={(e) => setCommitLimit(Number(e.target.value))}
            className="bg-slate-950 border border-slate-800 rounded-lg px-2.5 py-2 text-xs text-slate-300 shrink-0"
          >
            <option value={25}>25 commits</option>
            <option value={50}>50 commits</option>
            <option value={100}>100 commits</option>
            <option value={200}>200 commits</option>
          </select>
          <button
            type="submit"
            disabled={loading || !functionName.trim()}
            className="px-5 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold shadow transition-all active:scale-95 shrink-0"
          >
            {loading ? "Analyzing..." : "Analyze Impact"}
          </button>
        </form>
      </div>

      {error && (
        <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-xl text-xs text-red-400 flex items-center space-x-2">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Impact Report Card */}
      {report && (
        <div className="space-y-6">
          {/* Target Overview & Badge */}
          <div className="glass-panel p-6 rounded-xl flex flex-col sm:flex-row items-start sm:items-center justify-between gap-4">
            <div>
              <span className="text-[10px] font-bold uppercase tracking-wider text-slate-400 block">
                Target Analyzed
              </span>
              <div className="text-lg font-bold font-mono text-white mt-0.5">
                {report.target_function}()
              </div>
              <div className="text-xs text-slate-400 font-mono mt-0.5">
                {report.target_qualified_name} • {report.target_file_path}
              </div>
            </div>

            <div className="sm:text-right">
              <span
                className={`px-3 py-1 rounded-full text-xs font-bold uppercase tracking-wider inline-block ${report.impact_level === "LOW"
                  ? "badge-low"
                  : report.impact_level === "MEDIUM"
                    ? "badge-medium"
                    : "badge-high"
                  }`}
              >
                {report.impact_level} IMPACT
              </span>
              <span className="text-[11px] text-slate-400 block mt-1">
                {report.heuristic_rationale}
              </span>
            </div>
          </div>

          {/* AI Risk Assessment Card */}
          <div className="glass-panel p-5 rounded-xl border-l-4 border-l-indigo-500 bg-slate-900/60">
            <span className="text-[10px] font-bold uppercase tracking-wider text-indigo-400 block mb-1">
              Architecture Impact Assessment
            </span>
            <p className="text-xs text-slate-200 leading-relaxed">{report.analysis_summary}</p>
            <p className="text-[10px] text-slate-500 mt-2 italic">{report.disclaimer}</p>
          </div>

          {/* Callers, Indirect Callers, Callees & Affected Files */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Direct Callers */}
            <div className="glass-panel p-5 rounded-xl space-y-3">
              <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                Direct Dependents ({report.direct_callers.length})
              </h3>
              {report.direct_callers.length === 0 ? (
                <div className="text-xs text-slate-500 italic">
                  No direct upstream callers detected.
                </div>
              ) : (
                <div className="space-y-1.5 font-mono text-xs">
                  {report.direct_callers.map((c) => (
                    <button
                      key={c.id}
                      onClick={() =>
                        onNavigateToFile &&
                        onNavigateToFile(c.file_path, c.start_line, c.end_line)
                      }
                      className="w-full text-left p-2 bg-slate-900/80 hover:bg-slate-800 rounded border border-slate-800 flex items-center justify-between transition-colors"
                    >
                      <span className="text-emerald-400 font-semibold">{c.name}()</span>
                      <span className="text-slate-500 text-[10px]">
                        {c.file_path}:{c.start_line}
                      </span>
                    </button>
                  ))}
                </div>
              )}

              {report.indirect_callers.length > 0 && (
                <div className="pt-3 border-t border-slate-800 space-y-1.5">
                  <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
                    Indirect Dependents ({report.indirect_callers.length})
                  </h4>
                  <div className="space-y-1 font-mono text-xs">
                    {report.indirect_callers.map((c) => (
                      <button
                        key={c.id}
                        onClick={() =>
                          onNavigateToFile &&
                          onNavigateToFile(c.file_path, c.start_line, c.end_line)
                        }
                        className="w-full text-left p-2 bg-slate-900/60 hover:bg-slate-800 rounded border border-slate-800 flex items-center justify-between"
                      >
                        <span className="text-sky-300">
                          {c.name}() <span className="text-slate-500">d={c.depth}</span>
                        </span>
                        <span className="text-slate-500 text-[10px]">
                          {c.file_path}:{c.start_line}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            {/* Affected Files & Tests */}
            <div className="glass-panel p-5 rounded-xl space-y-3">
              <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                Affected Files ({report.affected_files.length})
              </h3>
              <div className="space-y-1.5 font-mono text-xs">
                {report.affected_files.map((file) => {
                  const isTest = report.relevant_tests.includes(file);
                  return (
                    <button
                      key={file}
                      onClick={() => onNavigateToFile && onNavigateToFile(file)}
                      className={`w-full text-left p-2 rounded border flex items-center justify-between transition-colors ${isTest
                        ? "bg-amber-500/10 border-amber-500/20 text-amber-300 hover:bg-amber-500/20"
                        : "bg-slate-900/80 border-slate-800 text-slate-300 hover:bg-slate-800"
                        }`}
                    >
                      <div className="flex items-center space-x-2 min-w-0">
                        <FileCode className="h-3.5 w-3.5 shrink-0" />
                        <span className="truncate">{file}</span>
                      </div>
                      {isTest && (
                        <span className="text-[10px] font-bold uppercase tracking-wider bg-amber-500/20 px-1.5 py-0.5 rounded text-amber-400 shrink-0">
                          Test Suite
                        </span>
                      )}
                    </button>
                  );
                })}
              </div>

              {report.callees.length > 0 && (
                <div className="pt-3 border-t border-slate-800 space-y-1.5">
                  <h4 className="text-[11px] font-bold text-slate-400 uppercase tracking-wider">
                    Outgoing Callees ({report.callees.length})
                  </h4>
                  <div className="flex flex-wrap gap-1.5 font-mono text-[11px]">
                    {report.callees.map((c) => (
                      <button
                        key={c.id}
                        onClick={() =>
                          onNavigateToFile &&
                          onNavigateToFile(c.file_path, c.start_line, c.end_line)
                        }
                        className="px-2 py-1 rounded bg-slate-900 border border-slate-800 hover:border-indigo-500/40 text-slate-300"
                      >
                        {c.name}()
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* Git Time-Machine Hotspots */}
          {report.git_available && report.hotspots && report.hotspots.length > 0 && (
            <div className="glass-panel p-5 rounded-xl space-y-3">
              <div className="flex items-center justify-between">
                <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                  Git Hotspots on Call Path ({report.hotspots.length})
                </h3>
                <span className="text-[11px] font-mono text-slate-500">
                  last {report.commits_analyzed} commit(s)
                </span>
              </div>
              <div className="space-y-1.5 font-mono text-xs">
                {report.hotspots.map((h) => (
                  <button
                    key={h.id}
                    onClick={() =>
                      onNavigateToFile && onNavigateToFile(h.file_path, h.start_line, h.end_line)
                    }
                    className="w-full text-left p-2 bg-slate-900/80 hover:bg-slate-800 rounded border border-slate-800 flex items-center justify-between gap-2 transition-colors"
                  >
                    <div className="min-w-0">
                      <span className="text-amber-300 font-semibold">{h.name}()</span>
                      <span className="text-slate-500 text-[10px] ml-2 truncate">
                        {h.file_path}:{h.start_line}
                      </span>
                    </div>
                    <span className="text-[10px] text-slate-300 shrink-0">
                      {h.commits} commit(s) • ±{h.lines_changed} lines
                    </span>
                  </button>
                ))}
              </div>
            </div>
          )}

          {/* Dependency Chains */}
          {report.dependency_paths.length > 0 && (
            <div className="glass-panel p-5 rounded-xl space-y-3">
              <h3 className="text-xs font-bold text-slate-300 uppercase tracking-wider">
                Execution Chains ({report.dependency_paths.length})
              </h3>
              <div className="space-y-1 font-mono text-xs">
                {report.dependency_paths.map((path, idx) => (
                  <div
                    key={idx}
                    className="p-2 bg-slate-950/60 rounded text-slate-300 flex items-center space-x-2"
                  >
                    <ArrowRight className="h-3.5 w-3.5 text-indigo-400 shrink-0" />
                    <span>{path}</span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
