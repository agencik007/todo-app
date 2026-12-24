# Task mascot plan

> **Status:** The interactive mascot, idle cycle, weather gestures, task reactions and development preview are implemented.
> **Scope:** `frontend/`, `e2e/`, docs.

The "Add task" floating button becomes a lively mascot: the button is its body, with two big,
realistic eyes in the middle, a small "+" under them and two arms. No head, no legs.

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
- **Gaze.** `MascotGaze` aims each eye on its own at the pointer, a touch or the focused
  element. Viewing distance scales with eye height. The round irises move by at most 23% of
  their diameter horizontally and 17% vertically. The upper lid follows the eye up and down.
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
- **Check for a scene every 30 s**, only after a break of at least 10 s and before yawning.
- **Joy on completing a task.**
- **A "Mascot" switch in the user menu settings** (on by default): motion that never stops next to
  content must be possible to turn off (WCAG 2.2.2). Off leaves the plain "+" button.

## States

| State           | Motion                                        | Timing                                        |
| --------------- | --------------------------------------------- | --------------------------------------------- |
| `idle` breathe  | Body expands, hands follow slightly later     | 4 s loop with easing                          |
| `idle` blink    | Single or double blink                        | 3–8 s between checks, 2–4.6 s in the evening |
| `idle` mischief | Wave, stretch or balance                      | After a short pause                           |
| `press`         | Crouch, narrow eyes and raise arms            | Until release or cancellation                 |
| `joy`           | Twist, double bounce or leap with smiling eyes | 700 ms                                        |

## Trip

At each eligible check MascotService draws from a weighted pool, excluding the previous
three choices. The somersault (3.6 s) and pirouette (3 s) end in two seconds of dizziness.
The walk takes 12 s. Hands trail the steps by 70 ms. During a pirouette the
arms tuck in as the spin accelerates, then spread to brake. The eyes stop spinning
before the last balance corrections. Shorter scenes include reading, coffee, balancing, sneaking,
hiding, push-ups, stretching, juggling, a balloon and a magic trick. Morning increases
the chance of coffee or stretching. Afternoon favours juggling, balancing and walking.
From 19:00 local time, reading and yawning become more likely. Yawns get another
boost after 21:00. With weather enabled the
current conditions can add a fan, umbrella, shivering, wind, thunder or building a snowman.

- The balloon carries the character above the viewport. After three seconds away it
  reappears in a burst of light at the original button. A small plus marks the active
  button throughout the absence. Resize, reduced motion and opening a form cancel the flight.
- The list column clips its content, so for the trip the drawing is a `popover` in the browser's top
  layer, pinned over the button; the distances are measured when it starts.
- The flying drawing lets clicks through; the empty button stays where it was and still works.
- No trip with `prefers-reduced-motion`, with a dialog open, in a hidden tab, or when the button is
  disabled. Task feedback interrupts an outing. During a form jump the latest reaction waits for landing.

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
  twice on entry. It ignores the pointer, doesn't look around and never travels.
- Off in the settings: no perch. With `prefers-reduced-motion`: no jump, it is simply there and
  points, with its eyes straight ahead.

On create and edit, focusing the description raises a hand and a thought bubble.
Leaving the description makes both hands point at the submit button until the title
or description regains focus. An empty title redirects the guide to the title field.
With reduced motion the bubble, eyes and hands hold their poses.

## State transitions

Each button or form mascot owns its own `MascotState` in the `todo-mascot` directory.
The component connects Angular inputs and browser events to that controller.
`MascotIdle` detects gestures and inactivity, `MascotGaze` measures eyes and caret
positions, and `MascotFlight` owns the top layer and Web Animations.

The controller ranks events by source. From highest to lowest, the order is
form transfers, pointer interactions and waking, task feedback, weather, autonomous
scenes, sleep and idle. Weather and autonomous scenes cannot wake a sleeping mascot.
A guided form falls back to its current field pose when a temporary scene ends.

During a transfer or interaction, each task replaces the pending reaction.
Landing or finishing the gesture plays that reaction once. New task feedback
also replaces an active task reaction. Lower priority background events expire
immediately. A completed trip or pirouette leads to dizziness only on a normal finish.

Timed scenes share one completion timer per instance. A jump ends on the browser
animation finish event. Each callback checks the active scene identity so a late
completion cannot stop its successor. Resizing ends a pinned flight and preserves
pending feedback. Hiding the tab, disabling the mascot or switching to reduced motion
clears the pending reaction and cancels the scene.

## Motion rules

Only `transform` and `opacity` move. The button (the hit area) stays still; its content jumps. With
`prefers-reduced-motion` nothing moves, the eyes included, and joy only fades in the smiling eyes.

TodoStore.feedback records a successful or locally queued change once. Creation gets a nod,
undo gets surprise, and a rejected save gets confusion. Within 15 seconds completions
progress from joy to motivation, applause, pride and dancing. Overdue tasks get relief.
Finishing the last open task across all categories takes priority and triggers confetti.

## Attention and rest

The first visit of the local day gets a wave. Fast passes near the button lift the
hands sooner. The eyes keep their usual travel limits. The first idle check after
650 ms of hover starts a curious tilt, followed by a shy peek after 2.2 seconds.
A primary pointer press crouches the mascot until release, cancellation or window
blur. The button still opens the form through its normal click handler. Switching
to reduced motion cancels the hold. A release outside the button opens no form.
Circling the button quickly makes the character dizzy. After 15 seconds of inactivity the
mascot looks curious (concerned if a visible task is overdue), then bored at 45 seconds,
yawns at 90 and sleeps at 120. At night it wears a sleeping cap unless the Christmas hat
is on. Moving, pressing a key or scrolling wakes it up. Hidden tabs cancel scenes.

## Dev preview

In `ng serve` a button in the bottom left corner unfolds `TodoMascotPreviewComponent`.
It plays `idle`, a blink, the mischief, a glance, `joy`, all three outings, dizziness, thinking, a jump and the task form on the mascot
on screen, plays the weather (rain, storm, snow, sun, the speech bubble, back to the real forecast), turns the mascot off and on, and shows its `data-state`. While it is unfolded no trip starts
on its own. Mascots register with `MascotPreviewService` in dev mode only. A new state needs a button
there. The expanded bar counts down the remaining seconds of timed animations
and shows when the scheduler will next check whether a button outing can start.

Repeated Joy previews cycle through the three jumps. Test the hold on the actual
add button with the toolbar collapsed. The development bar derives its extra buttons from sceneDuration in core/services/mascot-scenes.ts.
Add both translations under MASCOT_PREVIEW. Explicit preview scenes override ordinary events and discard task feedback.
Selecting another scene or closing the bar ends a sleep preview immediately.
