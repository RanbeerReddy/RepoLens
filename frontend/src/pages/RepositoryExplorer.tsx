import React, { useState, useEffect, useRef } from "react";
import {
  FileCode,
  Code2,
  Boxes,
  Search,
  ChevronRight,
  AlertCircle,
} from "lucide-react";
import { FileDetails, Repository } from "../types";
import { listFiles, getFileDetails } from "../services/api";

interface RepositoryExplorerProps {
  activeRepo: Repository;
  initialFile?: { filePath: string; startLine?: number; endLine?: number } | null;
  onOpenImpact?: (funcName: string) => void;
}

export const RepositoryExplorer: React.FC<RepositoryExplorerProps> = ({
  activeRepo,
  initialFile,
  onOpenImpact,
}) => {
  const [files, setFiles] = useState<string[]>([]);
  const [fileFilter, setFileFilter] = useState("");
  const [selectedFile, setSelectedFile] = useState<string | null>(
    initialFile?.filePath || null
  );
  const [fileDetails, setFileDetails] = useState<FileDetails | null>(null);
  const [loadingFile, setLoadingFile] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [highlightRange, setHighlightRange] = useState<{
    start: number;
    end: number;
  } | null>(
    initialFile?.startLine
      ? { start: initialFile.startLine, end: initialFile.endLine || initialFile.startLine }
      : null
  );
  const [selectedFunc, setSelectedFunc] = useState<string | null>(null);
  const targetLineRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (initialFile?.filePath) {
      setSelectedFile(initialFile.filePath);
      if (initialFile.startLine) {
        setHighlightRange({
          start: initialFile.startLine,
          end: initialFile.endLine || initialFile.startLine,
        });
      }
      setSelectedFunc(null);
    }
  }, [initialFile]);

  useEffect(() => {
    setError(null);
    listFiles(activeRepo.id)
      .then((res) => {
        setFiles(res);
        if (!initialFile?.filePath && (!selectedFile || !res.includes(selectedFile)) && res.length > 0) {
          setSelectedFile(res[0]);
        }
      })
      .catch((err: any) => {
        setError(err.message || "Failed to load repository files.");
      });
  }, [activeRepo.id]);

  useEffect(() => {
    if (!selectedFile) return;
    setLoadingFile(true);
    setError(null);
    getFileDetails(activeRepo.id, selectedFile)
      .then((data) => setFileDetails(data))
      .catch((err: any) => {
        setFileDetails(null);
        setError(err.message || "Failed to load file contents.");
      })
      .finally(() => setLoadingFile(false));
  }, [selectedFile, activeRepo.id]);

  useEffect(() => {
    if (!loadingFile && fileDetails && targetLineRef.current) {
      targetLineRef.current.scrollIntoView({ block: "center", behavior: "smooth" });
    }
  }, [loadingFile, fileDetails, highlightRange]);

  const filteredFiles = files.filter((f) =>
    f.toLowerCase().includes(fileFilter.toLowerCase())
  );

  return (
    <div className="h-[calc(100vh-112px)] flex overflow-hidden">
      {/* Left Sidebar: File Tree */}
      <div className="w-72 border-r border-slate-800 bg-[#0d1322] flex flex-col shrink-0">
        <div className="p-3 border-b border-slate-800">
          <div className="relative">
            <Search className="h-3.5 w-3.5 absolute left-3 top-2.5 text-slate-500" />
            <input
              type="text"
              placeholder="Filter files..."
              value={fileFilter}
              onChange={(e) => setFileFilter(e.target.value)}
              className="w-full bg-slate-900 border border-slate-800 rounded-lg pl-8 pr-3 py-1.5 text-xs text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500"
            />
          </div>
          <div className="text-[10px] text-slate-500 mt-2 px-1">
            {filteredFiles.length} of {files.length} files
          </div>
        </div>

        <div className="flex-1 overflow-y-auto p-2 space-y-0.5">
          {filteredFiles.map((f) => (
            <button
              key={f}
              onClick={() => {
                setSelectedFile(f);
                setSelectedFunc(null);
                setHighlightRange(null);
              }}
              className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs font-mono flex items-center space-x-2 transition-colors ${
                selectedFile === f
                  ? "bg-indigo-600/15 text-indigo-300 font-semibold border border-indigo-500/20"
                  : "text-slate-400 hover:bg-slate-800/60 hover:text-slate-200"
              }`}
            >
              <FileCode className="h-3.5 w-3.5 shrink-0 text-slate-500" />
              <span className="truncate">{f}</span>
            </button>
          ))}
        </div>
      </div>

      {/* Center: Source Code Viewer */}
      <div className="flex-1 flex flex-col bg-[#0b0f19] overflow-hidden">
        {selectedFile && (
          <div className="h-10 border-b border-slate-800 px-4 flex items-center justify-between text-xs text-slate-400 bg-slate-900/40 shrink-0">
            <div className="flex items-center space-x-2 font-mono">
              <span className="text-slate-200">{selectedFile}</span>
              {fileDetails && (
                <span className="text-slate-500">({fileDetails.total_lines} lines)</span>
              )}
            </div>
            {highlightRange && (
              <span className="text-[11px] font-mono text-indigo-300 bg-indigo-500/10 border border-indigo-500/20 px-2 py-0.5 rounded">
                Lines {highlightRange.start}-{highlightRange.end}
              </span>
            )}
          </div>
        )}

        <div className="flex-1 overflow-auto p-4 font-mono text-xs">
          {error ? (
            <div className="p-4 bg-red-500/10 border border-red-500/20 rounded-xl text-xs text-red-400 flex items-center space-x-2">
              <AlertCircle className="h-4 w-4 shrink-0" />
              <span>{error}</span>
            </div>
          ) : loadingFile ? (
            <div className="text-slate-500 text-center py-12">Loading file contents...</div>
          ) : fileDetails ? (
            <div className="space-y-0.5">
              {fileDetails.source.split("\n").map((line, idx) => {
                const lineNum = idx + 1;
                const isHighlighted =
                  highlightRange !== null &&
                  lineNum >= highlightRange.start &&
                  lineNum <= highlightRange.end;
                const isAnchor = highlightRange !== null && lineNum === highlightRange.start;

                return (
                  <div
                    key={idx}
                    ref={isAnchor ? targetLineRef : undefined}
                    className={`flex items-start hover:bg-slate-800/30 px-2 rounded ${
                      isHighlighted ? "bg-indigo-950/50 border-l-2 border-indigo-400" : ""
                    }`}
                  >
                    <span className="w-10 shrink-0 text-slate-600 select-none text-right pr-4">
                      {lineNum}
                    </span>
                    <pre className="text-slate-300 whitespace-pre overflow-x-visible">
                      {line || " "}
                    </pre>
                  </div>
                );
              })}
            </div>
          ) : (
            <div className="text-slate-500 text-center py-12">Select a file to view code.</div>
          )}
        </div>
      </div>

      {/* Right Sidebar: AST & File Inspector */}
      {fileDetails && (
        <div className="w-80 border-l border-slate-800 bg-[#0d1322] flex flex-col shrink-0 overflow-y-auto p-4 space-y-6">
          {fileDetails.file_type && fileDetails.file_type !== "python" && (
            <div className="p-3 bg-slate-900/80 border border-slate-800 rounded-lg text-xs text-slate-300 space-y-1.5">
              <span className="text-[10px] uppercase font-bold text-slate-500 block">
                File Info
              </span>
              <div className="flex items-center justify-between">
                <span className="text-slate-400">Category</span>
                <span className="px-2 py-0.5 rounded bg-amber-500/10 text-amber-300 font-mono text-[10px] uppercase">
                  {fileDetails.file_type}
                </span>
              </div>
              {fileDetails.language && (
                <div className="flex items-center justify-between">
                  <span className="text-slate-400">Format</span>
                  <span className="font-mono text-slate-200">{fileDetails.language}</span>
                </div>
              )}
              <p className="text-[11px] text-slate-500 pt-1">
                Indexed into search and chat for full-text and semantic lookup.
              </p>
            </div>
          )}

          {fileDetails.docstring && (
            <div className="p-3 bg-slate-900/80 border border-slate-800 rounded-lg text-xs text-slate-300">
              <span className="text-[10px] uppercase font-bold text-slate-500 block mb-1">
                Module Docstring
              </span>
              <p className="italic text-slate-400">{fileDetails.docstring}</p>
            </div>
          )}

          {fileDetails.classes.length > 0 && (
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2 flex items-center space-x-1.5">
                <Boxes className="h-3.5 w-3.5 text-purple-400" />
                <span>Classes ({fileDetails.classes.length})</span>
              </h3>
              <div className="space-y-2">
                {fileDetails.classes.map((cls) => (
                  <div
                    key={`${cls.name}-${cls.start_line}`}
                    onClick={() => {
                      setSelectedFunc(null);
                      setHighlightRange({ start: cls.start_line, end: cls.end_line });
                    }}
                    className="p-2.5 bg-slate-900/60 border border-slate-800/80 hover:border-purple-500/40 rounded-lg text-xs cursor-pointer transition-colors"
                  >
                    <div className="font-bold text-purple-300 font-mono">{cls.name}</div>
                    {cls.bases.length > 0 && (
                      <div className="text-[11px] text-slate-500 mt-0.5">
                        Inherits: {cls.bases.join(", ")}
                      </div>
                    )}
                    <div className="text-[10px] text-slate-500 mt-1">
                      Lines {cls.start_line} - {cls.end_line}
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}

          {fileDetails.functions.length > 0 && (
            <div>
              <h3 className="text-xs font-bold uppercase tracking-wider text-slate-400 mb-2 flex items-center space-x-1.5">
                <Code2 className="h-3.5 w-3.5 text-emerald-400" />
                <span>Functions & Methods ({fileDetails.functions.length})</span>
              </h3>
              <div className="space-y-2">
                {fileDetails.functions.map((fn) => {
                  const key = `${fn.qualified_name}:${fn.start_line}`;
                  const isSelected = selectedFunc === key;
                  return (
                    <div
                      key={key}
                      onClick={() => {
                        if (isSelected) {
                          setSelectedFunc(null);
                          setHighlightRange(null);
                        } else {
                          setSelectedFunc(key);
                          setHighlightRange({ start: fn.start_line, end: fn.end_line });
                        }
                      }}
                      className={`p-2.5 rounded-lg border text-xs cursor-pointer transition-all ${
                        isSelected
                          ? "bg-indigo-950/40 border-indigo-500/40"
                          : "bg-slate-900/60 border-slate-800/80 hover:border-slate-700"
                      }`}
                    >
                      <div className="flex items-center justify-between">
                        <span className="font-bold text-emerald-300 font-mono">
                          {fn.class_name ? `${fn.class_name}.` : ""}
                          {fn.name}()
                        </span>
                        <span className="text-[10px] text-slate-500">
                          L{fn.start_line}-{fn.end_line}
                        </span>
                      </div>

                      <div className="text-[11px] font-mono text-slate-400 truncate mt-1">
                        {fn.signature}
                      </div>

                      {fn.calls.length > 0 && (
                        <div className="text-[11px] text-slate-500 mt-1">
                          Calls: {fn.calls.slice(0, 3).join(", ")}
                          {fn.calls.length > 3 && ` +${fn.calls.length - 3}`}
                        </div>
                      )}

                      {onOpenImpact && (
                        <button
                          onClick={(e) => {
                            e.stopPropagation();
                            onOpenImpact(fn.qualified_name || fn.name);
                          }}
                          className="mt-2 text-[10px] font-semibold text-indigo-400 hover:text-indigo-300 flex items-center space-x-1"
                        >
                          <span>Analyze Change Impact</span>
                          <ChevronRight className="h-3 w-3" />
                        </button>
                      )}
                    </div>
                  );
                })}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
};
