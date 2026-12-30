import type { TreeNode } from "../api/types";

/** All expanded directory keys (used to open the whole tree by default). */
export function collectDirKeys(node: TreeNode, prefix = ""): string[] {
  const key = prefix ? `${prefix}/${node.name}` : node.name;
  if (node.type === "file") return [];
  return [key, ...(node.children ?? []).flatMap((c) => collectDirKeys(c, key))];
}

/** Files visible under the currently expanded directories. */
export function flattenFiles(
  node: TreeNode,
  expanded: Set<string>,
  prefix = "",
): { path: string; name: string }[] {
  const key = prefix ? `${prefix}/${node.name}` : node.name;
  if (node.type === "file") return [{ path: node.path ?? key, name: node.name }];
  if (!expanded.has(key)) return [];
  return (node.children ?? []).flatMap((c) => flattenFiles(c, expanded, key));
}

/** Every file in the tree, regardless of expansion. */
export function collectFiles(node: TreeNode, acc: { path: string; name: string }[] = []) {
  if (node.type === "file") {
    acc.push({ path: node.path ?? node.name, name: node.name });
  } else {
    for (const child of node.children ?? []) collectFiles(child, acc);
  }
  return acc;
}

/** Every Python file, sorted by path — the valid targets for test generation. */
export function collectPythonFiles(node: TreeNode): { path: string; name: string }[] {
  return collectFiles(node)
    .filter((f) => f.path.endsWith(".py"))
    .sort((a, b) => a.path.localeCompare(b.path));
}

/** Monaco language id for a repository path. */
export function languageOf(path?: string | null): string {
  if (!path) return "plaintext";
  const lower = path.toLowerCase();
  if (lower.endsWith(".py")) return "python";
  if (lower.endsWith(".ts") || lower.endsWith(".tsx")) return "typescript";
  if (lower.endsWith(".js") || lower.endsWith(".jsx")) return "javascript";
  if (lower.endsWith(".json")) return "json";
  if (lower.endsWith(".md")) return "markdown";
  if (lower.endsWith(".yml") || lower.endsWith(".yaml")) return "yaml";
  if (lower.endsWith(".css")) return "css";
  if (lower.endsWith(".html")) return "html";
  if (lower.endsWith(".sh")) return "shell";
  return "plaintext";
}
