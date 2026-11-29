/** Shared UTF-16 range helpers for the CodeMirror adapter internals. */

export function normalizeRange(value) {
  const from = Number(value?.from);
  const to = Number(value?.to);
  if (!Number.isInteger(from) || !Number.isInteger(to) || from < 0 || to < from) return null;
  return { from, to };
}

/** Map a source range through a ChangeSet using explicit boundary affinity. */
export function mapRange(range, changes, fromBias = 1, toBias = -1) {
  if (!range || !changes) return range ? { ...range } : null;
  const from = changes.mapPos(range.from, fromBias);
  const to = changes.mapPos(range.to, toBias);
  return { from: Math.min(from, to), to: Math.max(from, to) };
}
