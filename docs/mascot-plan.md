# Task mascot plan

> **Status:** Idle, joy, gaze, three outings, dizzy landings and the task form poses are implemented.
> **Scope:** `frontend/`, `e2e/`, docs.

The "Add task" floating button becomes a lively mascot: the button is its body, with two big,
realistic eyes in the middle, a small "+" under them and two arms. No head, no legs. Later it should
dance and remind about tasks.

```
   \ .--------. /   arms
    `| (o)(o) |'    eyes that follow the pointer (and blink)
     |   +    |     the former button = body (56 px, 52 px on mobile)
     '--------'
```

## Eyes

The eyes are what the mascot is about.

- **Drawing.** Each eye is a clipped eyeball (white, greyer and slightly pink towards the edges, with
  the upper lid's shadow) holding a blue iris with fibres, a dark limbal ring, an amber ring around
  the pupil and the pupil. Reflections stay put while the iris moves under them. Upper lid for
  blinking, lower lid for smiling eyes, both in the body's colour.
- **Gaze.** `TodoMascotComponent` aims each eye on its own at the pointer, a touch or the focused
  element, as if at a point 70 px in front of the screen: the eyes cross when the pointer is between
  them, and a turned iris is drawn narrower along the turn. The upper lid follows the eye up and down.
  The aim is written once per frame to `--look-*` custom properties on the eyes, without signals,
  so following the pointer never runs change detection.
- **Looking around.** After 4 s without pointer, touch or focus, the eyes glance at random places,
  now and then back at the user.
- **Pupils** widen while the button is hovered and in joy, narrow during the trip.
- Straight ahead during the trip (the drawing spins), with `prefers-reduced-motion` and when the
  button is disabled.

## Decisions

- **CSS, no new library**, plus a little TypeScript that aims the eyes. Rive was rejected: a `.riv`
  file is made in Rive's editor and can't be written as code. `TodoMascotComponent`'s inputs allow
  swapping the drawing later.
- **Calm idle with occasional mischief**, since the mascot sits next to a list people read.
- **One of three outings every 30 s**, a deliberate exception to the calm.
- **Joy on completing a task.**
- **A "Mascot" switch in the user menu settings** (on by default): motion that never stops next to
  content must be possible to turn off (WCAG 2.2.2). Off leaves the plain "+" button.

## States

| State           | Motion                                        | Timing                                     |
| --------------- | --------------------------------------------- | ------------------------------------------ |
| `idle` breathe  | body moves up and down slightly               | 4 s loop, `ease-in-out`                    |
| `idle` blink    | upper lids close (~60 ms) and open (~150 ms)  | a single and a double blink in a 6 s loop  |
| `idle` mischief | wave and a small hop                          | the last ~1.2 s of a 14 s loop, CSS only   |
| `joy`           | crouch and jump, arms up, smiling eyes at you | once, 700 ms; arms use the button's spring |

## Trip

Outings start 30 seconds apart. The first is a 3.6-second somersault trip off the left
edge and back from the right. The next is a 12-second upright walk along the same route.
The third is a three-second pirouette with five clockwise turns in the plane of
the screen. The face stays visible throughout. The somersault and pirouette
end with two seconds of swaying, circling eyes and orbiting stars. The cycle survives
opening and closing the form. A postponed outing keeps its turn.

- The list column clips its content, so for the trip the drawing is a `popover` in the browser's top
  layer, pinned over the button; the distances are measured when it starts.
- The flying drawing lets clicks through; the empty button stays where it was and still works.
- No trip with `prefers-reduced-motion`, with a dialog open, in a hidden tab, or when the button is
  disabled. A task completed during a trip is celebrated once the outing and any dizziness finish.

## On the task form

The button disappears while the task form (create or edit) is open, so the mascot jumps onto the
form instead and back onto the button when it closes (save, Escape or ×).

- **Jump.** 820 ms: a ballistic arc (90 px above a straight line) with a somersault the way it flies,
  then a landing squash. `TodoMascotComponent.jumpIn(from, to)` draws it with Web Animations, pinned
  as a `popover` like the trip, so neither the list column nor the dialog's mask hides it.
- **Where from.** `TodoListComponent` measures the leaving mascot (the button, or the perch) in an
  effect on `formVisible`: a component's effects run before its template drops it. The jump onto the
  form starts right away; the dialog is still zooming in (`scale(0.93)` → 1), so the landing spot is
  worked out for the dialog at full size. With no button to measure (the list still loading), it
  drops in from above.
- **Perch.** On the dialog's top edge, right of the middle. The dialog is at most
  `calc(90% - 3.5rem)` tall, so centred it keeps at least 5% + 28 px above it (60 px on a 640 px
  screen) and the mascot stays on screen. Not a `margin-top`: PrimeNG clears the margin when the
  header is pressed (to drag it), so the dialog jumped under the pointer and the header's button lost
  the click. Not a `translate` either: dragging measures the box including it, so the dialog crept
  down. The perch never takes clicks.
- **Guide.** There (`guide` input = the title field) its eyes follow the caret, reading along as the
  title is typed, and its left arm, stretched out, points at the start of the field and pokes it
  twice every 2.6 s. It ignores the pointer, doesn't look around and never travels.
- Off in the settings: no perch. With `prefers-reduced-motion`: no jump, it is simply there and
  points, with its eyes straight ahead.

On create and edit, focusing the description raises a hand and a thought bubble.
Leaving the description makes both hands point at the submit button until the title
or description regains focus. An empty title redirects the guide to the title field.
With reduced motion the bubble, eyes and hands hold their poses.

## Motion rules

Only `transform` and `opacity` move. The button (the hit area) stays still; its content jumps. With
`prefers-reduced-motion` nothing moves, the eyes included, and joy only fades in the smiling eyes.

`TodoStore.completedTick` grows when a task is completed (checkbox, `x` shortcut, command palette,
also while offline), without waiting for the server.

## Dev preview

In `ng serve` a button in the bottom left corner unfolds `TodoMascotPreviewComponent`.
It plays `idle`, a blink, the mischief, a glance, `joy`, all three outings, dizziness, thinking, a jump and the task form on the mascot
on screen, plays the weather (rain, storm, snow, sun, the speech bubble, back to the real forecast), turns the mascot off and on, and shows its `data-state`. While it is unfolded no trip starts
on its own. Mascots register with `MascotPreviewService` in dev mode only. A new state needs a button
there. The expanded bar counts down the remaining seconds of timed animations
and shows when the scheduler will next check whether a button outing can start.

## Later stages

- `remind`: a speech bubble and a wave when tasks are due today or overdue (`dueStatus` in
  `todos/utils/due-date.util.ts`), rate-limited and dismissible.
- `dance`: after completing the last open task.
- `sleep`: in the evening or offline.
