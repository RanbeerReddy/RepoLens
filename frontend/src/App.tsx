import React, { useState, useEffect, useCallback } from "react";
import { Navbar } from "./components/Navbar";
import { TabNavigation, TabType } from "./components/TabNavigation";
import { RegisterModal } from "./components/RegisterModal";
import { Dashboard } from "./pages/Dashboard";
import { RepositoryExplorer } from "./pages/RepositoryExplorer";
import { GraphExplorer } from "./pages/GraphExplorer";
import { ChatView } from "./pages/ChatView";
import { ImpactView } from "./pages/ImpactView";
import { Repository } from "./types";
import {
  fetchHealth,
  listRepositories,
  registerRepository,
  uploadRepository,
} from "./services/api";

export const App: React.FC = () => {
  const [repositories, setRepositories] = useState<Repository[]>([]);
  const [activeRepo, setActiveRepo] = useState<Repository | null>(null);
  const [activeTab, setActiveTab] = useState<TabType>("dashboard");
  const [isRegisterOpen, setIsRegisterOpen] = useState(false);
  const [health, setHealth] = useState({ api: false, neo4j: false, llm: false });

  const [explorerTarget, setExplorerTarget] = useState<{
    filePath: string;
    startLine?: number;
    endLine?: number;
  } | null>(null);
  const [impactTargetFunc, setImpactTargetFunc] = useState<string | undefined>(undefined);

  const loadData = useCallback(async () => {
    const [h, reposResult] = await Promise.allSettled([
      fetchHealth(),
      listRepositories(),
    ]);
    if (h.status === "fulfilled") {
      setHealth(h.value);
    }
    if (reposResult.status === "fulfilled") {
      const repos = reposResult.value;
      setRepositories(repos);
      setActiveRepo((prev) => {
        if (repos.length === 0) return null;
        if (!prev) return repos[0];
        const refreshed = repos.find((r) => r.id === prev.id);
        return refreshed || repos[0];
      });
    }
  }, []);

  useEffect(() => {
    loadData();
    const interval = setInterval(loadData, 10000);
    return () => clearInterval(interval);
  }, [loadData]);

  const handleRegisterPath = async (path: string, name?: string) => {
    const created = await registerRepository({ path, name });
    await loadData();
    setActiveRepo(created);
    setActiveTab("dashboard");
  };

  const handleRegisterGit = async (gitUrl: string, name?: string) => {
    const created = await registerRepository({ git_url: gitUrl, name });
    await loadData();
    setActiveRepo(created);
    setActiveTab("dashboard");
  };

  const handleUploadZip = async (file: File, name?: string) => {
    const created = await uploadRepository(file, name);
    await loadData();
    setActiveRepo(created);
    setActiveTab("dashboard");
  };

  const handleNavigateToFile = (
    filePath: string,
    startLine?: number,
    endLine?: number
  ) => {
    setExplorerTarget({ filePath, startLine, endLine });
    setActiveTab("explorer");
  };

  const handleOpenImpact = (funcName: string) => {
    setImpactTargetFunc(funcName);
    setActiveTab("impact");
  };

  return (
    <div className="min-h-screen bg-[#0b0f19] text-slate-100 flex flex-col">
      <Navbar
        repositories={repositories}
        activeRepo={activeRepo}
        onSelectRepo={(r) => {
          setActiveRepo(r);
          setExplorerTarget(null);
          setImpactTargetFunc(undefined);
        }}
        onOpenRegister={() => setIsRegisterOpen(true)}
        health={health}
      />

      <TabNavigation
        activeTab={activeTab}
        onTabChange={(t) => setActiveTab(t)}
        hasActiveRepo={!!activeRepo}
      />

      <main className="flex-1 overflow-auto">
        {activeTab === "dashboard" && (
          <Dashboard
            activeRepo={activeRepo}
            repositories={repositories}
            onSelectRepo={(r) => setActiveRepo(r)}
            onRefreshRepos={loadData}
            onOpenRegister={() => setIsRegisterOpen(true)}
            onNavigateToTab={(t) => setActiveTab(t)}
            onNavigateToFile={handleNavigateToFile}
          />
        )}

        {activeTab === "explorer" && activeRepo && (
          <RepositoryExplorer
            activeRepo={activeRepo}
            initialFile={explorerTarget}
            onOpenImpact={handleOpenImpact}
          />
        )}

        {activeTab === "graph" && activeRepo && (
          <GraphExplorer
            activeRepo={activeRepo}
            onNavigateToFile={handleNavigateToFile}
            onOpenImpact={handleOpenImpact}
          />
        )}

        {activeTab === "chat" && activeRepo && (
          <ChatView
            activeRepo={activeRepo}
            onNavigateToFile={handleNavigateToFile}
          />
        )}

        {activeTab === "impact" && activeRepo && (
          <ImpactView
            activeRepo={activeRepo}
            initialFunction={impactTargetFunc}
            onNavigateToFile={handleNavigateToFile}
          />
        )}
      </main>

      <RegisterModal
        isOpen={isRegisterOpen}
        onClose={() => setIsRegisterOpen(false)}
        onRegisterPath={handleRegisterPath}
        onRegisterGit={handleRegisterGit}
        onUploadZip={handleUploadZip}
      />
    </div>
  );
};
