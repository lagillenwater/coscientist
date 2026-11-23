# Lessons: how the co-scientist is calibrated over time

The co-scientist improves from its own record, slowly and with your approval.
Nothing here changes by itself.

## Three layers, from loose to firm

1. **`inbox.md`: observations.** Raw and append-only. Anything that might
   teach something goes here the moment it happens: a correction you made, a
   forecast that data contradicted, a citation the auditor struck, a roundup
   item you said was useless, a tool that failed. One line each, dated, with
   where it came from. An observation is not a rule.
2. **`LESSONS.md`: accepted lessons.** Short standing guidance, grouped by
   role. Every agent reads its own section before it works. A lesson enters
   only when you accept it, and each carries the observations it rests on.
3. **The agent and skill files.** Changed only for a lesson that has held up:
   it recurred, or you asked for it directly. Shown to you as a diff first,
   and committed by itself so it can be undone.

## The numbers behind it

- `sessions/LEDGER.md`: every judge forecast beside what the data later
  showed, and your own prior beside both. This is the long-run calibration.
- `calibration/`: optional known-answer cases, for when a faster reading is
  wanted. Not required.
- `COST.md` in each session, run and roundup: what it actually cost.

## Rules

- **One case is an anecdote.** A single miss becomes a lesson only if you say
  so. Otherwise it waits in the inbox until it recurs. Rewriting a role after
  one bad forecast teaches it the last case, not the next one.
- **Lessons cannot weaken the protocol.** A lesson may sharpen how a role
  works. It may not relax an evidence rule, remove a control, or tell a role
  to agree more. Changes of that kind are changes to `PROTOCOL.md`, made
  deliberately.
- **Lessons expire.** Each has a review date. At a retro, a lesson with no
  supporting observation since it was accepted is questioned, and dropped if
  nothing speaks for it. The file is capped at about 40 lessons.
- **Withdrawn lessons are struck, not deleted**, with the date and reason, so
  a discarded idea is not rediscovered and reinstated.
- **Outcomes outrank opinions.** Where a lesson from your feedback and a
  lesson from data disagree, the retro shows you both.

## How it runs

- During any session, when you correct or comment, the orchestrator appends
  it to `inbox.md` in your words.
- Each roundup ends with one or two questions. Answer under them in the
  published file, or in conversation; the next roundup logs your answers to
  `inbox.md`.
- `/coscientist retro` reads the inbox, the ledger, the audits and the costs
  since the last retro, and proposes lessons, withdrawals and, rarely, file
  changes. You accept or reject each one.
- `/coscientist lesson <text>` records a lesson you dictate, straight into
  `LESSONS.md`.
