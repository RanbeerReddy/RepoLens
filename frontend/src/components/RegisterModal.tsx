import React, { useState } from "react";
import { X, Folder, GitBranch, Upload, AlertCircle } from "lucide-react";

interface RegisterModalProps {
  isOpen: boolean;
  onClose: () => void;
  onRegisterPath: (path: string, name?: string) => Promise<void>;
  onRegisterGit: (gitUrl: string, name?: string) => Promise<void>;
  onUploadZip: (file: File, name?: string) => Promise<void>;
}

type Mode = "path" | "git" | "zip";

export const RegisterModal: React.FC<RegisterModalProps> = ({
  isOpen,
  onClose,
  onRegisterPath,
  onRegisterGit,
  onUploadZip,
}) => {
  const [mode, setMode] = useState<Mode>("path");
  const [path, setPath] = useState("");
  const [gitUrl, setGitUrl] = useState("");
  const [zipFile, setZipFile] = useState<File | null>(null);
  const [name, setName] = useState("");
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  if (!isOpen) return null;

  const resetAndClose = () => {
    setPath("");
    setGitUrl("");
    setZipFile(null);
    setName("");
    setError(null);
    onClose();
  };

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError(null);

    if (mode === "path" && !path.trim()) {
      setError("Please provide a valid local directory path.");
      return;
    }
    if (mode === "git" && !gitUrl.trim()) {
      setError("Please provide a valid Git repository URL.");
      return;
    }
    if (mode === "zip" && !zipFile) {
      setError("Please select a .zip archive of a Python repository.");
      return;
    }

    setLoading(true);
    try {
      if (mode === "path") {
        await onRegisterPath(path.trim(), name.trim() || undefined);
      } else if (mode === "git") {
        await onRegisterGit(gitUrl.trim(), name.trim() || undefined);
      } else if (zipFile) {
        await onUploadZip(zipFile, name.trim() || undefined);
      }
      resetAndClose();
    } catch (err: any) {
      setError(err.message || "Failed to register repository.");
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/70 backdrop-blur-sm p-4">
      <div className="bg-slate-900 border border-slate-800 rounded-xl max-w-md w-full p-6 shadow-2xl relative">
        <button
          onClick={resetAndClose}
          disabled={loading}
          className="absolute top-4 right-4 text-slate-400 hover:text-white transition-colors"
        >
          <X className="h-5 w-5" />
        </button>

        <div className="flex items-center space-x-3 mb-5">
          <div className="h-10 w-10 rounded-lg bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center text-indigo-400">
            <Folder className="h-5 w-5" />
          </div>
          <div>
            <h2 className="text-base font-bold text-white">Register Repository</h2>
            <p className="text-xs text-slate-400">
              Add a Python codebase from disk, Git URL, or .zip archive.
            </p>
          </div>
        </div>

        {/* Mode Switcher */}
        <div className="grid grid-cols-3 gap-1.5 bg-slate-950 p-1 rounded-lg border border-slate-800 mb-4">
          <button
            type="button"
            onClick={() => {
              setMode("path");
              setError(null);
            }}
            className={`flex items-center justify-center space-x-1.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              mode === "path"
                ? "bg-indigo-600 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Folder className="h-3.5 w-3.5" />
            <span>Local Path</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("git");
              setError(null);
            }}
            className={`flex items-center justify-center space-x-1.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              mode === "git"
                ? "bg-indigo-600 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <GitBranch className="h-3.5 w-3.5" />
            <span>Git URL</span>
          </button>
          <button
            type="button"
            onClick={() => {
              setMode("zip");
              setError(null);
            }}
            className={`flex items-center justify-center space-x-1.5 py-1.5 rounded-md text-xs font-semibold transition-colors ${
              mode === "zip"
                ? "bg-indigo-600 text-white"
                : "text-slate-400 hover:text-slate-200"
            }`}
          >
            <Upload className="h-3.5 w-3.5" />
            <span>Zip Upload</span>
          </button>
        </div>

        {error && (
          <div className="mb-4 p-3 bg-red-500/10 border border-red-500/20 rounded-lg text-xs text-red-400 flex items-start space-x-2">
            <AlertCircle className="h-4 w-4 shrink-0 mt-0.5" />
            <span>{error}</span>
          </div>
        )}

        <form onSubmit={handleSubmit} className="space-y-4">
          {mode === "path" && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                Directory Path <span className="text-red-400">*</span>
              </label>
              <input
                type="text"
                placeholder="e.g. D:\projects\my-app or /workspace/repos/my-app"
                value={path}
                onChange={(e) => setPath(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono transition-colors"
                disabled={loading}
                autoFocus
              />
              <p className="text-[11px] text-slate-500 mt-1">
                In Docker, host repos mounted under <code className="text-slate-400">/workspace/repos</code> can be referenced by folder name or full container path.
              </p>
            </div>
          )}

          {mode === "git" && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                Git Clone URL <span className="text-red-400">*</span>
              </label>
              <input
                type="url"
                placeholder="https://github.com/org/repository.git"
                value={gitUrl}
                onChange={(e) => setGitUrl(e.target.value)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 font-mono transition-colors"
                disabled={loading}
                autoFocus
              />
            </div>
          )}

          {mode === "zip" && (
            <div>
              <label className="block text-xs font-semibold text-slate-300 mb-1">
                Repository .zip Archive <span className="text-red-400">*</span>
              </label>
              <input
                type="file"
                accept=".zip"
                onChange={(e) => setZipFile(e.target.files?.[0] || null)}
                className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-xs text-slate-300 file:mr-3 file:py-1 file:px-3 file:rounded-md file:border-0 file:text-xs file:font-semibold file:bg-indigo-600 file:text-white hover:file:bg-indigo-500"
                disabled={loading}
              />
            </div>
          )}

          <div>
            <label className="block text-xs font-semibold text-slate-300 mb-1">
              Repository Label <span className="text-slate-500 font-normal">(Optional)</span>
            </label>
            <input
              type="text"
              placeholder="e.g. repolens-backend"
              value={name}
              onChange={(e) => setName(e.target.value)}
              className="w-full bg-slate-950 border border-slate-800 rounded-lg px-3 py-2 text-sm text-slate-200 placeholder-slate-500 focus:outline-none focus:border-indigo-500 transition-colors"
              disabled={loading}
            />
          </div>

          <div className="pt-2 flex justify-end space-x-3">
            <button
              type="button"
              onClick={resetAndClose}
              className="px-4 py-2 text-xs font-semibold text-slate-400 hover:text-white transition-colors"
              disabled={loading}
            >
              Cancel
            </button>
            <button
              type="submit"
              disabled={loading}
              className="px-4 py-2 bg-indigo-600 hover:bg-indigo-500 disabled:opacity-50 text-white rounded-lg text-xs font-semibold shadow-md transition-all active:scale-95"
            >
              {loading ? "Registering..." : "Register Repository"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
};
