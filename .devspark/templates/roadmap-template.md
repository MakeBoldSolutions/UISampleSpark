# Roadmap and Prospective Spec Template

<!-- DevSpark — © 2026 Make Bold Solutions. Source: https://dev.makeboldspark.com -->

A roadmap is optional, shift-left planning: a product Vision, and the current best path from today's
application to it, divided into right-sized increments. It is not a delivery workflow, a status board,
or a gate. `/devspark-roadmap` owns it; `/devspark-specify` reads a Prospective Spec only when the
developer names one.

> **The Vision defines the destination. The Roadmap discovers the journey.**

| Layer     | Artifact                         | Answers                                   | Changes when                                  |
| --------- | -------------------------------- | ----------------------------------------- | --------------------------------------------- |
| Intent    | `vision.md`                      | What are we building, and why?           | The destination changes (developer-confirmed) |
| Strategy  | `roadmap.md` and Prospective Specs | What is the best path from here?         | Evidence, delivery, or a better path emerges  |
| Execution | `/devspark-specify` delivery     | What are we implementing now?            | Every increment                               |

Each layer references the one above it and never repeats it.

## Layout

Relative to the roadmap root (default `.devspark.work/roadmap/`, or `roadmap.root` in
`.devspark.work/devspark.json`):

```text
vision.md                 product intent; optional, written only after the developer confirms it
roadmap.md
specs/
  ps-001-<slug>.md
  complete/
    ps-002-<slug>.md      resolved (complete or dropped) items, staged until release
follow-ups.md             optional; work that remains after the development merges
```

`ps-NNN` identifiers are permanent and never reused. `scripts/roadmap-check.py check` reports the next
free id.

### Existing shared roadmaps

An existing roadmap can keep its published paths without maintaining a second copy. Place an optional
`.devspark-roadmap.json` in its root:

```json
{
  "overview": "00-roadmap.md",
  "vision": "00-vision.md",
  "legacy_ids": true,
  "preserve_paths": true,
  "supporting_files": {
    "specs/complete/PS-07-intake.md": "ps-007"
  }
}
```

`overview` and `vision` name distinct Markdown files directly in the root. `legacy_ids` accepts existing two-digit,
case-insensitive IDs and filenames: `PS-07` and `ps-007` identify the same item. New items still use
the reported `ps-NNN` ID. `preserve_paths` keeps every item's published path regardless of status;
repair will not move items and release will not archive them. Each primary item needs the standard
YAML metadata below; two primary files may not share an ID. A `supporting_files` entry associates an
existing supplementary document with its primary item without counting or archiving it. Supporting
files must already exist directly in `specs/` or `specs/complete/`. Invalid layout configuration is
reported, not ignored.

The checker reports the selected overview as `ROADMAP_FILE`, the vision as `VISION_FILE` (and
whether it exists as `VISION_PRESENT`), path preservation as `PRESERVE_PATHS`,
supporting documents in `SUPPORTING`, and an explicitly requested supporting document as
`REQUESTED_SUPPORTING`. A consumer repository can set
`roadmap.root` to the shared root; the layout and roadmap remain owned by the planning repository.

## `vision.md`

The destination: product intent, independent of implementation. Concise, readable by someone who has
never used DevSpark, and stable. It holds no sprint plans, tasks, speculative architecture, or
technology choices unless one is a nonnegotiable product constraint. Omit sections that add nothing.

```markdown
# Vision: <product>

## Product Purpose

The problem it solves and why it matters.

## Target Users and Outcomes

Who it is for and what they can achieve with it.

## Defining Attributes

What the finished product feels like: the qualities and nonfunctional characteristics that define it.

## Essential Capabilities

What users must be able to accomplish.

## Explicit Exclusions

What the product is not, and the capabilities and complexity it deliberately avoids.

## Success Criteria

Observable or measurable outcomes that show the product meets its vision, and what "complete" means.

## Nonnegotiable Constraints

Product constraints that any path must honor.
```

## `roadmap.md`

The journey: the current best path from today's application to the Vision. It links `vision.md`
rather than repeating it, and stays shorter than the delivery work it guides.

```markdown
# Roadmap: <product or application>

## Vision

[Vision](vision.md), summarized in one or two sentences.

## Current Reality

What the application demonstrably does today, with evidence (paths, commits, tests, observed behavior):
verified, partial, documented but unverified, missing, and unknown. For a greenfield product, say that
nothing exists yet.

## Vision Delta

The meaningful differences between Current Reality and the Vision; this is also the remaining work.

| Area | Classification | Gap | Increment |
| ---- | -------------- | --- | --------- |
| <capability or attribute> | Keep, Improve, Add, Remove, or Investigate | <what must change, not how> | [ps-001](specs/ps-001-<slug>.md) |

## Strategy

The chosen direction for each significant area (evolve, modernize selectively, or replace) and why,
the alternatives considered and why they lost, and the inversion risks the path avoids. Keep it
proportional to the decision.

## Experiments and Uncertainties

Consequential assumptions, and the smallest experiment that would settle each.

## Journey

Increments in order, elaborated progressively:

- **Near term**: concrete, right-sized Prospective Specs.
- **Medium term**: expected capabilities, dependencies, and decisions still to make.
- **Long term**: directional outcomes and major uncertainties, without Prospective Specs yet.

## Open Decisions

Decisions the developer still has to make, with what each depends on.

## Decisions

Significant, developer-approved planning decisions and changes of direction, newest first, each with
its basis. Not every tracking observation.

## Delivered

Permanent live records of every archived Prospective Spec. Release archival repoints roadmap links to
the archived copies and adds one explicit-status line here for every item, including items already
linked elsewhere. These records preserve ids and dependency status after referring specs are archived:

- [ps-002-<slug>](<relative path to its archived copy>) — complete; archived with release <version>
- [ps-003-<slug>](<relative path to its archived copy>) — dropped; archived with release <version>
```

The checker reads these live Delivered records, never the archived copies. A bare archive link without
an explicit resolved status is `unknown` and does not satisfy dependencies. For an older record,
confirm completion or dropping from current code and Git delivery evidence, then record the
developer-approved status here. Do not infer completion from an archive link or inspect archived files.

An overview written before Vision support (`Direction`, `Current Baseline`, `Themes`) remains valid.
Move it to this shape only when the developer revises it; never rewrite it just to conform. Only the
Delivered and Evidence Reviewed sections are read by tooling.

`## Evidence Reviewed` is optional. It records the last commit a completed progress review covered, so the
next review starts there. A shared roadmap has one line per repository:

```markdown
## Evidence Reviewed

- `3c97bd7a10` (2026-12-16)
```

## Prospective Spec (`specs/ps-NNN-<slug>.md`)

A Prospective Spec (PS) is the smallest cohesive, independently verifiable and shippable increment
that advances the roadmap. **Tasks divide implementation work. Prospective Specs divide deliverable
outcomes.** An increment may be an experiment: its outcome is the evidence that settles a consequential
uncertainty, and it ships when that evidence exists and the application is still healthy.

```markdown
---
id: ps-NNN
title: <outcome in a few words>
status: proposed        # proposed | active | complete | dropped
order: 10               # optional; lower comes first
depends_on: []          # ids of delivered prerequisites, e.g. [ps-001]
blockers: []            # optional non-PS prerequisites or decisions, described in plain language
delivery: []            # branch, commit, or pull request references once delivery starts
slices: []              # optional; an umbrella lists the ids of the slice PSs that deliver it
---

# ps-NNN: <title>

## Outcome

What will exist, why it matters, and the Vision Delta gap it closes.

## Current Reality

Relevant existing behavior and the evidence for it.

## Scope and Independence

In scope, out of scope, and the standalone shipping boundary: if this PS were completed and every
later roadmap item were canceled, the application would remain healthy, complete, and releasable.

## Future Health

Related technical debt to leave cleaner, compatibility concerns, and credible future options this
increment must not close off.

## Dependencies and Decisions

Delivered prerequisites, constraints, decisions that shape the delivery boundary, and open questions.

## Completion Expectations

How to recognize that the outcome is independently complete and safe, and what it must teach before
later commitments rely on it.
```

Keep a PS short. It is not an implementation specification: no task lists, file-by-file plans, test
inventories, line-level instructions, or repeated status audits. Once delivery starts, the delivery
branch and its code, tests, and Knowledge own the detail. Keep only the current assessment in the PS;
Git keeps its history.

## Follow-ups (`follow-ups.md`)

Optional. Work that is not development, such as switching a feature on, an approval or a monitoring check,
can outlive the PS that led to it. If the team has a tracker, record it there. Otherwise keep it in one
`follow-ups.md` in the roadmap root:

````markdown
# Follow-ups

## fu-001: Enable CSV export in production

```yaml
status: open
owner: platform team
review_by: 2027-01-31
specs: [ps-004]
```

Turn on the export setting after the January release, then export one sample project.
````

| Field       | Required                  | Value                                                       |
| ----------- | ------------------------- | ----------------------------------------------------------- |
| `status`    | Always                    | `open`, `blocked`, `done` or `dropped`                      |
| `owner`     | Always                    | A role or team                                              |
| `review_by` | When `open` or `blocked`  | The date to look at it again, as `YYYY-MM-DD`               |
| `specs`     | No                        | The PS ids it relates to, in any status, including archived |
| `evidence`  | When `done`               | One or more links or references                             |
| `reason`    | When `blocked` or `dropped` | Plain text                                                |

`fu-NNN` ids are permanent: keep resolved entries, and take the next id from the check. Name a follow-up in a
work record's leftovers as `tracked in fu-NNN`. An overdue follow-up is a warning; follow-ups never block a
release or reopen a PS. Keep personal, patient and secret data out of the file.

## Status

| Status     | Meaning                                                           | Location          |
| ---------- | ----------------------------------------------------------------- | ----------------- |
| `proposed` | Captured (including right-sized) before active delivery           | `specs/`          |
| `active`   | Explicitly handed to `/devspark-specify`                          | `specs/`          |
| `complete` | Delivery evidence shows the outcome shipped (merged, at minimum) | `specs/complete/` |
| `dropped`  | Intentionally not pursued; the reason stays in the PS             | `specs/complete/` |

Existing `ready` items remain valid and follow the same blocker and dependency checks; no migration
is required by DevSpark. Other tools may require changing them to `proposed`. New items stay
`proposed` until delivery starts.

A PS is one shippable outcome, so its final merged PR closes it: `complete` is set once the work
records that deliver it are merged. Deployment, activation, approval or monitoring work never keeps a PS open; it stays
visible in its own record. There is no partial status. Each piece of scope a work record does not
finish gets one disposition: `done`, `later slice` (a later PR of this same PS, only while the record does
not close it), `moved to ps-NNN` (another PS), `tracked in <reference>` (work that is not development), or
`dropped: <reason>`. It is never leftover text in the closed PS. A PS that bundles several shippable
outcomes becomes an umbrella: it lists its slice PS ids in `slices`, carries no remaining-work list of
its own, and closes when every slice is `complete` or `dropped`. `roadmap-check audit` reports a PS
that should already be closed.

Planning status is not delivery evidence. Merged is not necessarily deployed, deployed is not
necessarily activated, and a complete capability may legitimately ship inactive. Code and Git evidence
take precedence over a stale planning claim. `depends_on` means merged, not live: when a PS needs a
prerequisite to be deployed or switched on, record that in `blockers`. Record only actual outstanding blockers, remove them when
resolved, and describe independently startable portions in the item rather than inventing a gate.
