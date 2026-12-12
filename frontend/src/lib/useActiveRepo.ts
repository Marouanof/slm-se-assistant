import { useEffect } from "react";
import { useRepos } from "../api/queries";
import type { Repo } from "../api/types";
import { useAppStore } from "../store/useAppStore";

/**
 * The single repository every screen should operate on. Falls back to the first
 * live repository and keeps the store in sync so navigation preserves context.
 * Returns `undefined` until the live GitHub list resolves (or when it is empty).
 */
export function useActiveRepo(): Repo | undefined {
  const { activeRepo, setActiveRepo } = useAppStore();
  const { data: repos } = useRepos();

  const repo = repos?.find((r) => r.fullName === activeRepo) ?? repos?.[0];

  useEffect(() => {
    if (repo && repo.fullName !== activeRepo) setActiveRepo(repo.fullName);
  }, [repo, activeRepo, setActiveRepo]);

  return repo;
}
