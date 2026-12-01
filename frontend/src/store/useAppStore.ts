import { create } from "zustand";

export type Severity = "info" | "warning" | "critical";

interface AppState {
  activeRepo: string;
  activeModel: string;
  activeView: string;
  selectedFile: string | null;
  selectedAgent: string | null;
  pr: string | null;
  setActiveRepo: (repo: string) => void;
  setActiveModel: (model: string) => void;
  setActiveView: (view: string) => void;
  setSelectedFile: (file: string | null) => void;
  setSelectedAgent: (agent: string | null) => void;
  setPr: (pr: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  activeRepo: "acme/backend",
  activeModel: "qwen-7b-lora",
  activeView: "dashboard",
  selectedFile: null,
  selectedAgent: null,
  pr: null,
  setActiveRepo: (activeRepo) => set({ activeRepo }),
  setActiveModel: (activeModel) => set({ activeModel }),
  setActiveView: (activeView) => set({ activeView }),
  setSelectedFile: (selectedFile) => set({ selectedFile }),
  setSelectedAgent: (selectedAgent) => set({ selectedAgent }),
  setPr: (pr) => set({ pr }),
}));
