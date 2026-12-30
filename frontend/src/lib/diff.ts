export interface DiffFile {
  path: string;
  original: string;
  modified: string;
}

/**
 * Turn a unified diff into per-file `{ original, modified }` text pairs so the
 * pair can be rendered by Monaco's diff editor (green/red gutters).
 *
 * The reconstructed text covers the changed hunks (context + changes), which is
 * exactly what a diff view should show — not the whole file.
 */
export function parseUnifiedDiff(diff: string): DiffFile[] {
  const files: DiffFile[] = [];
  let current: DiffFile | null = null;
  let inHunk = false;

  for (const line of diff.split("\n")) {
    if (line.startsWith("diff --git")) {
      if (current) files.push(current);
      current = { path: "", original: "", modified: "" };
      inHunk = false;
      continue;
    }
    if (!current) continue;

    if (!inHunk && line.startsWith("--- ")) continue;
    if (!inHunk && line.startsWith("+++ ")) {
      current.path = line.slice(4).trim().replace(/^[ab]\//, "");
      continue;
    }
    if (line.startsWith("@@")) {
      inHunk = true;
      continue;
    }
    if (!inHunk) continue;

    if (line.startsWith("+")) {
      current.modified += line.slice(1) + "\n";
    } else if (line.startsWith("-")) {
      current.original += line.slice(1) + "\n";
    } else if (line.startsWith(" ")) {
      const text = line.slice(1) + "\n";
      current.original += text;
      current.modified += text;
    }
  }
  if (current) files.push(current);
  return files;
}
