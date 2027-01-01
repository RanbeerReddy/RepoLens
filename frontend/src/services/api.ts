import {
  ChatResponse,
  FileDetails,
  GraphData,
  ImpactReport,
  Repository,
  SearchResult,
  SymbolItem,
} from "../types";

const API_ORIGIN = (import.meta.env.VITE_API_URL || "").replace(/\/$/, "");
const API_BASE = `${API_ORIGIN}/api`;

async function extractError(res: Response, fallback: string): Promise<string> {
  try {
    const data = await res.json();
    if (typeof data?.detail === "string") return data.detail;
  } catch {
    // Ignore parse error
  }
  return fallback;
}

export async function fetchHealth(): Promise<{ neo4j: boolean; llm: boolean; api: boolean }> {
  try {
    const [apiRes, neoRes, llmRes] = await Promise.all([
      fetch(`${API_ORIGIN}/health`),
      fetch(`${API_ORIGIN}/health/neo4j`),
      fetch(`${API_ORIGIN}/health/llm`),
    ]);
    const neo = neoRes.ok ? await neoRes.json() : { connected: false };
    const llm = llmRes.ok ? await llmRes.json() : { connected: false };
    return {
      api: apiRes.ok,
      neo4j: Boolean(neo.connected),
      llm: Boolean(llm.connected),
    };
  } catch {
    return { api: false, neo4j: false, llm: false };
  }
}

export async function listRepositories(): Promise<Repository[]> {
  const res = await fetch(`${API_BASE}/repositories`);
  if (!res.ok) throw new Error(await extractError(res, "Failed to load repositories"));
  return res.json();
}

export async function registerRepository(payload: {
  path?: string;
  git_url?: string;
  name?: string;
}): Promise<Repository> {
  const res = await fetch(`${API_BASE}/repositories`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Repository registration failed"));
  }
  return res.json();
}

export async function uploadRepository(file: File, name?: string): Promise<Repository> {
  const form = new FormData();
  form.append("file", file);
  if (name && name.trim()) {
    form.append("name", name.trim());
  }
  const res = await fetch(`${API_BASE}/repositories/upload`, {
    method: "POST",
    body: form,
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Repository upload failed"));
  }
  return res.json();
}

export async function deleteRepository(repoId: string): Promise<void> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}`, {
    method: "DELETE",
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Failed to delete repository"));
  }
}

export async function ingestRepository(repoId: string): Promise<any> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}/ingest`, {
    method: "POST",
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Ingestion failed"));
  }
  return res.json();
}

export async function listFiles(repoId: string): Promise<string[]> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}/files`);
  if (!res.ok) {
    throw new Error(await extractError(res, "Failed to list files"));
  }
  return res.json();
}

export async function getFileDetails(repoId: string, filePath: string): Promise<FileDetails> {
  const encodedPath = filePath
    .split("/")
    .map((segment) => encodeURIComponent(segment))
    .join("/");
  const res = await fetch(
    `${API_BASE}/repositories/${encodeURIComponent(repoId)}/files/${encodedPath}`
  );
  if (!res.ok) {
    throw new Error(await extractError(res, "Failed to load file details"));
  }
  return res.json();
}

export async function listSymbols(repoId: string, query = ""): Promise<SymbolItem[]> {
  const params = new URLSearchParams();
  if (query.trim()) params.set("query", query.trim());
  const qs = params.toString();
  const res = await fetch(
    `${API_BASE}/repositories/${encodeURIComponent(repoId)}/symbols${qs ? `?${qs}` : ""}`
  );
  if (!res.ok) {
    throw new Error(await extractError(res, "Failed to load symbols"));
  }
  return res.json();
}

export async function searchCode(
  repoId: string,
  query: string,
  limit = 8
): Promise<SearchResult[]> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}/search`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, limit }),
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Search failed"));
  }
  return res.json();
}

export async function askChat(
  repoId: string,
  query: string,
  top_k = 5
): Promise<ChatResponse> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}/chat`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query, top_k }),
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Chat request failed"));
  }
  return res.json();
}

export async function analyzeImpact(
  repoId: string,
  functionName: string,
  commitLimit = 50
): Promise<ImpactReport> {
  const res = await fetch(`${API_BASE}/repositories/${encodeURIComponent(repoId)}/impact`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ function_name: functionName, commit_limit: commitLimit }),
  });
  if (!res.ok) {
    throw new Error(await extractError(res, "Impact analysis failed"));
  }
  return res.json();
}

export async function getGraphData(
  repoId: string,
  focus?: string,
  limit = 80
): Promise<GraphData> {
  const params = new URLSearchParams();
  if (focus) params.set("focus", focus);
  params.set("limit", String(limit));
  const res = await fetch(
    `${API_BASE}/repositories/${encodeURIComponent(repoId)}/graph?${params.toString()}`
  );
  if (!res.ok) {
    throw new Error(await extractError(res, "Failed to load graph"));
  }
  return res.json();
}
