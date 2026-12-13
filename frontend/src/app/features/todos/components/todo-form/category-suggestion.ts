import { CategorySuggestion, SuggestedNewCategory } from '@api';

/** Where the form's category value came from. */
export type CategorySource = 'empty' | 'ai' | 'user';

export type SuggestionChip =
  | { kind: 'existing'; categoryId: number }
  | { kind: 'new'; category: SuggestedNewCategory };

export interface SuggestionState {
  categoryId: number | null;
  source: CategorySource;
  chip: SuggestionChip | null;
  reason: string | null;
  /** Undo or "No thanks" – no more suggestions for this form. */
  stopped: boolean;
}

/**
 * Applies one suggestion response to the form's category state. The latest
 * response wins over an AI value or chip, but never over a category the user
 * picked; only `high` with an existing category fills the field.
 */
export function reduceSuggestion(
  state: SuggestionState,
  response: CategorySuggestion,
): SuggestionState {
  if (state.stopped || state.source === 'user') {
    return state;
  }

  const reason = response.reason ?? null;
  const categoryId = response.categoryId ?? null;
  // A chip never sits next to an AI value: it replaces it.
  const withoutAiValue =
    state.source === 'ai'
      ? { categoryId: null, source: 'empty' as const }
      : { categoryId: state.categoryId, source: state.source };

  if (categoryId !== null && response.confidence === 'high') {
    return { ...state, categoryId, source: 'ai', chip: null, reason };
  }
  if (categoryId !== null && response.confidence === 'medium') {
    return {
      ...state,
      ...withoutAiValue,
      chip: { kind: 'existing', categoryId },
      reason,
    };
  }
  if (response.newCategory) {
    return {
      ...state,
      ...withoutAiValue,
      chip: { kind: 'new', category: response.newCategory },
      reason,
    };
  }
  return { ...state, ...withoutAiValue, chip: null, reason: null };
}
