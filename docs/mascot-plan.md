# Task mascot plan

> **Status:** stage 1 (`idle` and `joy`) implemented; the rest is a proposal.
> **Scope:** `frontend/`, `e2e/`, docs.

The "Add task" floating button becomes a lively mascot: the button with its "+" is the belly, and it
gets a head with eyes, arms and legs. Later it should jump, dance and remind about tasks.

```
      .-----.
      | o o |      head with eyes (blinks)
      |  ‿  |
   \ .-------. /   arms
    `|       |'
     |   +   |     the former button = belly (56 px, 52 px on mobile)
     '-------'
       d   b       legs
```

## Decisions

- **Plain CSS, no new library.** Rive was rejected: a `.riv` file is made in Rive's editor and
  can't be written as code. `TodoMascotComponent`'s inputs allow swapping the drawing later.
- **Calm idle with occasional mischief**, since the mascot sits next to a list people read.
- **Joy on completing a task.**
- **A "Mascot" switch in the user menu settings** (on by default): motion that never stops next to
  content must be possible to turn off (WCAG 2.2.2). Off leaves the plain "+" button.

## States (stage 1)

| State           | Motion                                             | Timing                                     |
| --------------- | -------------------------------------------------- | ------------------------------------------ |
| `idle` breathe  | belly and head move up and down slightly           | 4 s loop, `ease-in-out`                    |
| `idle` blink    | eyes `scaleY`                                      | once in a 5 s loop                         |
| `idle` mischief | wave and a small hop                               | the last ~1.2 s of a 14 s loop, CSS only   |
| `joy`           | crouch and jump, arms up, legs apart, happy face   | once, 700 ms; arms use the button's spring |

Only `transform` and `opacity` move. The button (the hit area) stays still; its content jumps. With
`prefers-reduced-motion` nothing moves and joy only fades in the happy face.

`TodoStore.completedTick` grows when a task is completed (checkbox, `x` shortcut, command palette,
also while offline), without waiting for the server.

## Later stages

- `remind`: a speech bubble and a wave when tasks are due today or overdue (`dueStatus` in
  `todos/utils/due-date.util.ts`), rate-limited and dismissible.
- `dance`: after completing the last open task.
- `sleep`: in the evening or offline.
