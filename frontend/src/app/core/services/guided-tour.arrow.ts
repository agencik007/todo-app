import type { PopoverDOM } from 'driver.js';

type Side = 'top' | 'right' | 'bottom' | 'left';

const SIDES: readonly Side[] = ['top', 'right', 'bottom', 'left'];

/** Corner radius of the popover (`--app-radius-lg`): the arrow keeps clear of it. */
const CORNER_RADIUS = 12;

/**
 * Points the popover's arrow at the middle of the highlighted element.
 *
 * driver.js aims it at the middle of where the element and the popover
 * overlap, which for a wide or tall element is not where a person looks. Here
 * the tip goes to the centre of the part of the element that is on screen,
 * kept clear of the popover's rounded corners. Call it from
 * `onPopoverPositioned`, after the library has chosen the side.
 */
export function aimArrow(
  popover: PopoverDOM,
  target: Element | undefined,
  viewport: Window,
): void {
  const { arrow, wrapper } = popover;
  const side = SIDES.find((s) =>
    arrow.classList.contains(`driver-popover-arrow-side-${s}`),
  );
  if (!target || !side) {
    return;
  }

  // An arrow on the left or right edge slides up and down, and vice versa.
  const slidesVertically = side === 'left' || side === 'right';
  const targetRect = target.getBoundingClientRect();
  const popoverRect = wrapper.getBoundingClientRect();

  const start = slidesVertically ? targetRect.top : targetRect.left;
  const end = slidesVertically ? targetRect.bottom : targetRect.right;
  const screen = slidesVertically ? viewport.innerHeight : viewport.innerWidth;
  const centre = (Math.max(start, 0) + Math.min(end, screen)) / 2;

  const popoverStart = slidesVertically ? popoverRect.top : popoverRect.left;
  const popoverLength = slidesVertically
    ? popoverRect.height
    : popoverRect.width;
  // `offsetWidth` ignores the 45° turn the stylesheet gives the arrow.
  const size = arrow.offsetWidth;
  const inset = CORNER_RADIUS + size / 2;
  const tip = Math.min(
    Math.max(centre - popoverStart, inset),
    popoverLength - inset,
  );
  // The arrow is placed inside the popover's border.
  const border = slidesVertically ? wrapper.clientTop : wrapper.clientLeft;
  const offset = `${tip - size / 2 - border}px`;

  if (slidesVertically) {
    arrow.style.top = offset;
  } else {
    arrow.style.left = offset;
  }
}
