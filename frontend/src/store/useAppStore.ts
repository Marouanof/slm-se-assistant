import { create } from "zustand";

interface AppState {
  /** `owner/name` of the repository every screen operates on (empty until repos load). */
  activeRepo: string;
  activeView: string;
  selectedFile: string | null;
  selectedAgent: string | null;
  pr: string | null;
  setActiveRepo: (repo: string) => void;
  setActiveView: (view: string) => void;
  setSelectedFile: (file: string | null) => void;
  setSelectedAgent: (agent: string | null) => void;
  setPr: (pr: string | null) => void;
}

export const useAppStore = create<AppState>((set) => ({
  activeRepo: "",
  activeView: "dashboard",
  selectedFile: null,
  selectedAgent: null,
  pr: null,
  setActiveRepo: (activeRepo) => set({ activeRepo }),
  setActiveView: (activeView) => set({ activeView }),
  setSelectedFile: (selectedFile) => set({ selectedFile }),
  setSelectedAgent: (selectedAgent) => set({ selectedAgent }),
  setPr: (pr) => set({ pr }),
}));
