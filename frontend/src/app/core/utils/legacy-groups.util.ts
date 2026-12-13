import type {
  OfflineSnapshot,
  PendingTodoChange,
} from '../services/offline-data.service';

// Categories were called "groups". A device may still hold a snapshot, or
// changes queued offline, with the old names; they are renamed when read. This
// stays after the API drops its LEGACY-GROUPS aliases: a queue can wait long.

const RENAMED_KEYS = [
  ['groupId', 'categoryId'],
  ['group', 'category'],
  ['groups', 'categories'],
] as const;

function renameKeys<T extends object>(value: T): T {
  const result = { ...value } as Record<string, unknown>;
  for (const [old, next] of RENAMED_KEYS) {
    if (old in result) {
      // A task from the current server carries both; the new one is right.
      if (!(next in result)) result[next] = result[old];
      delete result[old];
    }
  }
  return result as T;
}

export function upgradeSnapshot(
  stored: OfflineSnapshot | null,
): OfflineSnapshot | null {
  if (!stored) return stored;
  const snapshot = renameKeys(stored);
  return {
    ...snapshot,
    todos: (snapshot.todos ?? []).map((todo) => renameKeys(todo)),
  };
}

export function upgradeChange(change: PendingTodoChange): PendingTodoChange {
  switch (change.kind) {
    case 'create':
      return { ...change, todo: renameKeys(change.todo) };
    case 'update':
      return { ...change, changes: renameKeys(change.changes) };
    default:
      return change;
  }
}
