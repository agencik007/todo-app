/** A step of the guided tour, before it is matched to an element on the page. */
export interface TourStepDef {
  /**
   * `data-tour` anchors, tried in order: the first one that is on screen
   * wins. No selector means a centred step with nothing highlighted.
   */
  anchors?: readonly string[];
  /** i18n key under `TOUR.STEPS`. */
  key: string;
  /** Texts for an anchor that needs its own wording (e.g. the phone's menu button). */
  keyByAnchor?: Readonly<Record<string, string>>;
  side?: 'top' | 'bottom' | 'left' | 'right';
  /** Centred on the element unless a step says otherwise. */
  align?: 'start' | 'center' | 'end';
}

/** A step whose element was found and is visible. */
export interface ResolvedTourStep {
  def: TourStepDef;
  /** The i18n key under `TOUR.STEPS` to use (the def's, or its anchor's own). */
  key: string;
  element?: Element;
}

/**
 * The tour, in order. To add a step: put `data-tour="…"` on the element,
 * add it here and add `TOUR.STEPS.<KEY>.TITLE|DESCRIPTION` to both i18n files.
 * A step whose anchors are all missing or off screen (a phone, a collapsed
 * sidebar, an empty state) is dropped when the tour starts.
 */
export const TOUR_STEPS: readonly TourStepDef[] = [
  { key: 'WELCOME' },
  {
    key: 'CATEGORIES',
    // On phones the sidebar is behind the hamburger button.
    anchors: ['categories', 'menu-button'],
    keyByAnchor: { 'menu-button': 'CATEGORIES_MENU' },
    side: 'right',
  },
  { key: 'ADD_CATEGORY', anchors: ['add-category'], side: 'right' },
  { key: 'ADD_TASK', anchors: ['add-task'], side: 'left' },
  { key: 'FILTERS', anchors: ['filters'], side: 'bottom' },
  { key: 'SEARCH', anchors: ['search'], side: 'bottom' },
  { key: 'USER_MENU', anchors: ['user-menu'], side: 'bottom' },
];

/** The fewest steps worth a tour (a welcome and one real step is not). */
const MIN_STEPS = 3;

function isOnScreen(element: Element, viewport: Window): boolean {
  const rect = element.getBoundingClientRect();
  return (
    rect.width > 0 &&
    rect.height > 0 &&
    rect.right > 0 &&
    rect.bottom > 0 &&
    rect.left < viewport.innerWidth &&
    rect.top < viewport.innerHeight
  );
}

/**
 * Matches the steps to the page. Returns `[]` when too few steps are
 * possible, so a half-rendered page never gets a pointless tour.
 */
export function resolveTourSteps(
  root: ParentNode,
  viewport: Window,
  steps: readonly TourStepDef[] = TOUR_STEPS,
): ResolvedTourStep[] {
  const resolved: ResolvedTourStep[] = [];

  for (const def of steps) {
    if (!def.anchors) {
      resolved.push({ def, key: def.key });
      continue;
    }
    for (const anchor of def.anchors) {
      const element = root.querySelector(`[data-tour="${anchor}"]`);
      if (element && isOnScreen(element, viewport)) {
        resolved.push({
          def,
          key: def.keyByAnchor?.[anchor] ?? def.key,
          element,
        });
        break;
      }
    }
  }

  return resolved.length >= MIN_STEPS ? resolved : [];
}
