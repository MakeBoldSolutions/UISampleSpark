---
classification: full-spec
risk_level: medium
target_workflow: specify-full
required_artifacts: spec, plan, tasks
recommended_next_step: plan
required_gates: checklist, analyze, critic
depends_on: ["MakeBoldSolutions/NuGet: WebSpark.Bootswatch 5.4.0"]
supersedes: []
participants:
  owner: human
  planner: ai
  implementer: ai
  reviewer: human
  critic: ai
  scribe: ai
---

# Feature Specification: SPK CSS Garden

**Feature Branch**: `main` (the maintainer works directly on main)
**Created**: 2026-12-27
**Revised**: 2026-12-27
**Status**: Draft
**Input**: A CSS Zen Garden inspired area in UISampleSpark: one Employee/Department app, many Bootstrap and Tailwind themes. Revised to take Bootstrap themes from the `WebSpark.Bootswatch` package and to standardize the compiled React demos on the `spk-` class names.

> This file is working state. It stays in `.devspark.work/` until release archival. Durable code and knowledge must not link to it.

## Product Owner TLDR

UISampleSpark shows one domain built with many front-end patterns. The SPK CSS Garden shows one set of pages styled many ways. Visitors switch themes and compare Bootstrap with Tailwind on identical markup.

The two compiled React demos become one app that works with every theme. Bootstrap themes, including a new Make Bold theme, ship in the `WebSpark.Bootswatch` package so other sites can use them too.

## Decisions

### Made

| # | Decision | Effect |
| --- | --- | --- |
| D1 | Bootstrap themes come from the `WebSpark.Bootswatch` package | Themes and fonts are served by this site, with no CDN. Version 5.3.0 already includes 26 Bootswatch themes. |
| D2 | New and updated Bootstrap themes go in that package, starting with Make Bold | This repository holds no Bootstrap theme source. A theme change is a package release followed by an upgrade here. |
| D3 | The compiled React demos become one app that uses only `spk-` classes | One set of components works with Bootstrap and Tailwind themes. This replaces the ADR-004 rule that each design system keeps its own markup, so it needs a new ADR. |

### Confirmed by the maintainer on 2026-12-27

| # | Question | Answer |
| --- | --- | --- |
| P1 | Does the garden keep its server-rendered pages now that React uses the contract? | Yes. Razor Pages prove the same themes work without JavaScript. Dropping them would remove plan phases 4 and 5. |
| P2 | What happens to `/react/bootstrap/` and `/react/tailwind/`? | Both redirect to `/react/` with a starting theme from that framework. Patterns 10 and 11 become one, so the site shows ten patterns instead of eleven. |
| P3 | Which layout does the React list use? The demos use a table and cards today. | A table. Themes may show the rows as cards through CSS. |
| P4 | Which themes are in the first release? | Bootstrap: Make Bold and two stock themes. Tailwind: Make Bold and two custom themes. |
| P5 | Where does the garden appear in the menu? | As its own item, because it compares styling and not ways to build the app. |
| P6 | Where do Tailwind themes live? | In this repository until phase 6. Then they move to their own NuGet package, separate from `WebSpark.Bootswatch` (changed 2026-12-27). |

## Rationale Summary

### Core Problem

CSS demos are spread across a package demo, two Spark sites and two React apps. Their markup differs, so themes and frameworks cannot be compared fairly. The two React apps also repeat the same components with different class names.

### Decision Summary

Define one `spk-` design contract. Use it in one React app and in a server-rendered garden. Swap a single theme stylesheet to change the look.

### Key Drivers

- A fair comparison needs identical HTML.
- One component set is easier to maintain than two.
- Themes in the package can be reused by other sites.
- The existing domain, data services and shared React hooks are reused.

### Source Inputs

- UISampleSpark constitution v1.1.1
- ADR-004 (shared React foundation) and ADR-005 (.NET 11)
- `.knowledge/guides/SHARED_REACT.md`
- `WebSpark.Bootswatch` 5.3.0 and its theme build in `MakeBoldSolutions/NuGet`, `eng/themes`
- The rules inside the packaged theme stylesheets (see Tradeoffs Considered)

### External Contracts

- `MakeBoldSolutions/NuGet`: `WebSpark.Bootswatch`
  - Used today (5.3.0): `AddBootswatchBundledThemes()`, `options.AddTheme(name, url, description)`, `StyleCache.GetAllStyles()`, and files under `/_content/WebSpark.Bootswatch/themes/`.
  - Added in 5.4.0: the Make Bold theme, one `spk-` stylesheet for each theme, and the contract file.
  - Pin the exact version.
  - Drift policy: a change to theme names, URLs or the contract file is breaking. Re-run analyze and critic.

### Tradeoffs Considered

- **One bridge stylesheet that maps `spk-` classes to Bootstrap variables:** rejected. Many themes get their character from extra rules, not variables. Examples are Sketchy's uneven borders, Materia's shadows and Lux's capital letters. A variable-only bridge would lose them.
- **Bootstrap classes beside `spk-` classes in the markup:** rejected. It ties the HTML to one framework.
- **Selected for Bootstrap:** generate each `spk-` stylesheet from that theme's own rules when the package is built.
- **Two React apps with shared hooks (today):** replaced. The markup differs, so it cannot show the same HTML under two frameworks.
- **Bootstrap themes from npm in this repository:** rejected by D1 and D2.
- **Separate repository for the garden:** rejected. It duplicates the domain and deployment.

### Architectural Impact

- `client/apps/bootstrap` and `client/apps/tailwind` become one app. The `core` and `react` packages keep their behavior.
- New Razor Pages under `/Garden`, with their own layout. The shared site header uses Bootstrap classes and cannot be reused.
- `WebSpark.Bootswatch` returns to the project. It brings `WebSpark.HttpClientUtility` as a dependency, but that does not need registering.
- Publishing grows by about 11 MB because the package includes every bundled theme.
- The other nine patterns are unchanged.

### Reviewer Guidance

Check that no garden page or React component uses a framework class, and that both frameworks meet the same contract.

## Minimum Sufficient Change

```yaml
minimum_sufficient_change:
  minimum_valuable_outcome: "One React app that switches among three Bootstrap and three Tailwind themes with identical markup"
  explicitly_not_required:
    - "User-submitted themes"
    - "Authentication or persistent storage"
    - "Retiring the BootstrapSpark and TailwindSpark sites"
    - "Restyling the other nine patterns"
    - "Offering all 26 stock Bootswatch themes"
    - "Tailwind themes in the WebSpark.Bootswatch package"
    - "Creating, editing or deleting departments in the server-rendered pages"
  acceptable_manual_operations:
    - "Publishing a package release to add or change a Bootstrap theme"
    - "Visual review of each theme before release"
```

## User Scenarios & Testing

### User Story 1 - Switch themes in the React app (Priority: P1)

A visitor picks a theme and sees the same React app restyled, whichever framework built the theme.

**Why this priority**: It is the point of the garden, and it replaces two apps with one.

**Independent Test**: Load the directory under a Bootstrap and a Tailwind theme and compare the rendered markup.

**Acceptance Scenarios**:

1. **Given** the directory, **When** the visitor picks another theme, **Then** the styling changes, the content does not, and typed search text is kept.
2. **Given** a chosen theme, **When** the visitor reloads or opens a garden page, **Then** the theme persists.
3. **Given** a link with `?theme=<name>`, **When** opened, **Then** that theme applies.
4. **Given** an old link to `/react/bootstrap/` or `/react/tailwind/`, **When** opened, **Then** the app loads with a theme from that framework.

### User Story 2 - Manage employees and departments in React (Priority: P1)

A visitor completes every task the two React demos support today, under any theme.

**Why this priority**: Standardizing must not lose features. Real tables, forms and dialogs also test a theme.

**Independent Test**: Run the existing React browser tests against one theme from each framework.

**Acceptance Scenarios**:

1. **Given** any theme, **When** the visitor searches, filters, pages, or changes employees and departments, **Then** each task works as it does today.
2. **Given** an open dialog, **When** the visitor presses Escape, **Then** it closes and focus returns to the button that opened it.

### User Story 3 - Use the garden without JavaScript (Priority: P2)

A visitor lists, views, creates, edits and deletes employees in server-rendered pages under any theme.

**Why this priority**: It shows that the contract does not depend on React.

**Independent Test**: Run the full employee cycle with JavaScript disabled.

**Acceptance Scenarios**:

1. **Given** an invalid form, **When** submitted, **Then** each error shows next to its field.
2. **Given** a delete request, **When** JavaScript is on, **Then** a dialog confirms; **When** off, **Then** a confirmation page does.
3. **Given** JavaScript is off, **When** the visitor submits the theme picker, **Then** the page returns in that theme.

### User Story 4 - Departments and dashboard (Priority: P2)

A visitor browses departments with their employees and sees summary figures.

**Why this priority**: It adds cards, stats and charts to the showcase.

**Independent Test**: Check the figures against known test data.

**Acceptance Scenarios**:

1. **Given** test data, **When** the dashboard loads, **Then** headcount by department totals all employees.

### User Story 5 - Compare and learn (Priority: P2)

A developer reads how a theme was built.

**Why this priority**: UISampleSpark is a teaching project.

**Independent Test**: Open the theme page for one theme from each framework.

**Acceptance Scenarios**:

1. **Given** any theme, **When** its page is opened, **Then** the framework, intent, stylesheet size and source link are shown.

### Edge Cases

- Unknown or removed theme name: use the default theme.
- Theme stylesheet fails to load: the page stays readable, and the theme picker still works.
- Theme names with spaces, such as "Make Bold": saved and restored correctly.
- Long names and empty departments: no broken layout.
- An employee is deleted while another visitor edits it: show "not found". Do not create a new employee. The current service does create one.
- A visitor adds a department that is not in the original fixed list: it appears in every department field.
- App restart: data resets, theme choice remains.

## Requirements

### Functional Requirements

#### React standardization

- **FR-001**: One compiled React app MUST replace the Bootstrap and Tailwind apps and work with every theme.
- **FR-002**: The app MUST keep every feature that both demos have today: search, department filter, paging, refresh, employee and department create, edit and delete, light and dark, and the joke integration.
- **FR-003**: `/react/bootstrap/` and `/react/tailwind/` MUST redirect to the app with a starting theme from that framework.
- **FR-004**: The app MUST keep using the shared `core` and `react` packages and MUST NOT load a framework stylesheet of its own.
- **FR-005**: Tables MUST keep their table semantics for assistive technology, including when a theme shows rows as cards.

#### Garden pages

- **FR-006**: System MUST provide, under `/Garden`, a paged employee list, employee detail, create, edit and delete, departments, and a dashboard.
- **FR-007**: Garden pages MUST use `IEmployeeService` and the existing DTOs. The service MUST gain a way to return the total employee count for paging.
- **FR-008**: Employee forms MUST validate name, age, state, country and department before saving, and MUST list departments from the service.
- **FR-009**: All garden tasks MUST work without JavaScript.

#### Design contract

- **FR-010**: `Architectural constraint:` markup MUST be identical across themes within the React app and within each garden page. Only stylesheet references, theme picker state and anti-forgery tokens may differ. React and Razor markup may differ from each other.
- **FR-011**: React components and garden pages MUST use only `spk-` classes. This applies to the rendered HTML, including classes that ASP.NET form helpers add. State MUST come from HTML attributes (`aria-current`, `aria-invalid`, `disabled`, `open`).
- **FR-012**: Every theme MUST define these `--spk-` tokens: `color-primary`, `color-on-primary`, `color-surface`, `color-panel`, `color-text`, `color-muted`, `color-border`, `color-danger`, `color-success`, `color-focus`, `font-body`, `font-heading`, `space`, `radius`, `shadow`.
- **FR-013**: Every theme MUST style every class in the contract. The table is a draft until the spike ends.

| Area | Classes |
| --- | --- |
| Layout | `spk-shell`, `spk-header`, `spk-brand`, `spk-nav`, `spk-main`, `spk-footer`, `spk-section`, `spk-toolbar`, `spk-grid` |
| Text | `spk-title`, `spk-eyebrow`, `spk-lead`, `spk-muted`, `spk-link` |
| List | `spk-table`, `spk-row`, `spk-list`, `spk-pager`, `spk-empty` |
| Form | `spk-form`, `spk-field`, `spk-label`, `spk-input`, `spk-select`, `spk-error` |
| Actions | `spk-btn`, `spk-btn--primary`, `spk-btn--danger`, `spk-btn--small` |
| Containers | `spk-card`, `spk-dialog` |
| Data | `spk-stat`, `spk-chart`, `spk-badge`, `spk-avatar` |
| Feedback | `spk-alert`, `spk-alert--success`, `spk-alert--danger` |
| Helpers | `spk-icon`, `spk-visually-hidden`, `spk-skip-link`, `spk-theme-picker` |

- **FR-014**: The contract MUST have one source: a file in the `WebSpark.Bootswatch` package that lists the tokens and classes. Tests in both repositories MUST read it.
- **FR-015**: A contract change MUST be released in the package first. The upgrade here and the matching Tailwind theme changes MUST be in one commit.

#### Themes

- **FR-016**: Bootstrap themes MUST come from `WebSpark.Bootswatch`. New or changed Bootstrap themes MUST be made in that package, not here.
- **FR-017**: The package MUST provide one `spk-` stylesheet for each bundled theme, generated from that theme's own rules so its character is kept.
- **FR-018**: The package MUST add a Make Bold theme that uses the brand colors and fonts in `makebold.css`. It is the garden's default theme.
- **FR-019**: Each Tailwind theme MUST live in its own folder, with its tokens, styles and a README that states its intent. The folders are in `client/` until phase 6 moves them to their own NuGet package. Both theme packages MUST then use one shared copy of the contract.
- **FR-020**: Release 1 MUST offer at least three Bootstrap and three Tailwind themes, including a Make Bold theme for each.
- **FR-021**: Applying a theme MUST load one theme stylesheet. A theme MUST be added without editing a React component or garden page.
- **FR-022**: Theme files, fonts included, MUST be served by this site.
- **FR-023**: Every theme MUST support light and dark through `data-bs-theme`, using the existing `mbs-theme` preference. Without JavaScript, pages MUST use light or dark from the visitor's system setting.
- **FR-024**: Theme choice MUST be stored in a cookie so the server can send the right stylesheet with the first response, for both React and garden pages. A valid `?theme=` value takes precedence.
- **FR-025**: Theme names MUST be checked against the known list before use in any path.

#### Teaching and quality

- **FR-026**: Each theme MUST have a page at `/Garden/Themes/{name}` that shows its framework, intent, stylesheet size and source link.
- **FR-027**: Explanatory copy MUST match the implementation (constitution principle 18). This includes pattern counts, the home page, the README and `SHARED_REACT.md`.
- **FR-028**: Every offered theme MUST meet WCAG 2.2 AA contrast and keyboard focus visibility, in light and dark. A stock theme that fails MUST be fixed in the package or left out.
- **FR-029**: Every screen MUST be usable from 360 px width upward.
- **FR-030**: Automated tests MUST fail on a class outside the contract in rendered HTML, or on a theme that is missing a token or class.
- **FR-031**: CI MUST run when Razor Pages, static files or build scripts change on main. It does not today.

### Key Entities

- **Employee**: existing `EmployeeDto` (name, age 18 or over, state, country, department, gender).
- **Department**: existing `DepartmentDto` with its employees. Read-only in garden pages; editable in the React app.
- **Theme**: name, framework (Bootstrap or Tailwind), source (Bootswatch, Make Bold or this repository), intent and stylesheet. `Domain invariant:` a theme changes appearance only, never content or behavior.
- **Contract**: the versioned list of `--spk-` tokens and `spk-` classes that every theme supports.

## Success Criteria

- **SC-001**: Markup matches across all themes on every React and garden screen, apart from the exceptions in FR-010.
- **SC-002**: A new theme needs no component or page change.
- **SC-003**: All offered themes pass automated accessibility checks with no serious or critical findings, in light and dark.
- **SC-004**: Changing the theme takes one selection from any screen, plus a submit button when JavaScript is off.
- **SC-005**: Every task covered by today's React browser tests still passes, under one theme from each framework.
- **SC-006**: Pages make no theme or font requests to other sites.
- **SC-007**: The other nine patterns are visually unchanged, and their tests pass.

## Assumptions

- WCAG 2.2 AA and 360 px are the quality bar.
- The theme picker lists both frameworks together, labeled.
- `makebold.css` keeps styling the rest of the site. Replacing it with the packaged theme is later work.
