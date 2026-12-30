import { create } from "zustand";
import { persist } from "zustand/middleware";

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

/**
 * Persist only the active repository across reloads. Without this the store
 * reset to "" on every page load and `useActiveRepo` fell back to the first
 * repository GitHub returned — so a user who had selected a repo (and, e.g.,
 * generated/run its test suites) landed on a different repository's empty
 * Tests page after refreshing.
 */
export const useAppStore = create<AppState>()(
  persist(
    (set) => ({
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
    }),
    {
      name: "devslm-active-repo",
      partialize: (state) => ({
        activeRepo: state.activeRepo,
        selectedAgent: state.selectedAgent,
      }) as AppState,
    },
  ),
);
