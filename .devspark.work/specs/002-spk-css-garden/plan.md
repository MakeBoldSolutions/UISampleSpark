---
spec_semantic_hash: null
participants:
  owner: human
  planner: ai
  implementer: ai
  reviewer: human
  critic: ai
  scribe: ai
---

# Implementation Plan: SPK CSS Garden

**Branch**: `main` | **Date**: 2026-12-27 | **Spec**: [spec.md](spec.md)
**Status**: In progress. The maintainer confirmed P1 to P6 on 2026-12-27. Phases 0 to 4 are done. The analyze and critic gates have not run.

## Summary

Start with React, because the current app already has the tables, forms and dialogs that test a contract. Merge the two apps into one that uses `spk-` classes, and prove it with three themes. Then move the Bootstrap half into the `WebSpark.Bootswatch` package, and build the server-rendered garden on the same contract.

## Phases

| Phase | Repository | Work | Done when | Requirements |
| --- | --- | --- | --- | --- |
| **0. Prepare** | UISampleSpark | Write the ADR that replaces the separate-markup rule in ADR-004. Fix the CI triggers. | A change to a Razor Page alone starts Test & Build | FR-031 |
| **1. Spike** | UISampleSpark | Merge the two React apps into one with `spk-` classes. Try three themes: Sketchy (Bootstrap), a plain Make Bold (Bootstrap) and a Make Bold (Tailwind). Prototype the Bootstrap stylesheet generator. | Markup is identical in all three, light and dark. Sketchy still looks like Sketchy. The contract is frozen. | FR-001, 004, 005, 010 to 013, 017 |
| **2. Package 5.4.0** | NuGet | Add the contract file, the generator, an `spk-` stylesheet for every theme and the finished Make Bold theme. Fix or exclude themes that fail contrast. | The suite's checks pass and the maintainer approves the release | FR-014, 016 to 018, 028 |
| **3. React release** | UISampleSpark | Use package 5.4.0. Add the theme catalog, cookie, `?theme=`, picker, redirects and contract tests. Run the browser tests under both frameworks. Update the copy to ten patterns. | The two old apps are gone and no feature is lost | FR-002, 003, 015, 019, 021 to 025, 027, 030 |
| **4. Garden employees** | UISampleSpark | Add the garden layout and server-rendered employee pages with their own form model. Add the total count to the service. | The full cycle passes with JavaScript off | FR-006 to 009 |
| **5. Departments, dashboard and theme pages** | UISampleSpark | Add departments, stats, a server-rendered chart and `/Garden/Themes/{name}`. | Headcount matches the employee total | FR-006, 026 |
| **6. Themes and release** | Both | Finish three themes per framework. Move the Tailwind themes to their own NuGet package, and give the contract one home that both packages use. Run accessibility and 360 px checks on every screen. Add the menu item, changelog and deployment checks. | Every success criterion passes on the live site | FR-020, 028, 029 |

Phase 3 can go live on its own.

**Stop point:** if the generated Bootstrap stylesheet cannot keep a theme's look with identical markup, stop after phase 1 and review the contract before any package work.

## Key design choices

### One React app

- Create `client/apps/directory` from the two current apps, then delete `client/apps/bootstrap` and `client/apps/tailwind`.
- Use the table layout. Add explicit table roles, because CSS that turns rows into cards can remove table semantics in some browsers.
- Set `data-bs-theme` for both frameworks. Tailwind themes switch dark styles on that attribute instead of the `.dark` class.
- ASP.NET Core adds the theme stylesheet link when it serves the app's HTML. That avoids a flash and keeps theme validation on the server.
- Changing the theme in the app swaps that one link and saves the cookie. The page does not reload, so typed text is kept.

### Bootstrap themes in the package

- The theme build in the NuGet repository reads each finished theme stylesheet. For each contract class it copies the rules of the matching Bootstrap selectors, for example `.btn` and `.btn-primary` to `spk-btn` and `spk-btn--primary`.
- The result also includes the theme's variables, base element styles and fonts. A page needs only that file.
- State selectors are mapped to attributes, for example `.is-invalid` to `[aria-invalid="true"]`.
- `spk-stat`, `spk-chart` and other classes with no Bootstrap match use shared rules based on `--spk-` tokens.
- Make Bold is a custom Sass theme in `eng/themes/custom/make-bold`. Its fonts, Be Vietnam Pro and Inter Tight, ship with their licenses.
- Releasing 5.4.0 releases all nine packages in the suite, so it needs the maintainer's approval.

### Tailwind themes in this repository

- Each theme is a folder in `client/themes/`, with a CSS file that defines the tokens and styles each `spk-` class with `@apply`.
- The `client/` workspace builds them, because it already has Tailwind and runs on every .NET build. `build.js` runs only on publish, so tests could miss its output.

### Garden pages

- Use a form model with its own validation. `EmployeeDto` marks only name and state as required, and the service throws an exception for a bad age or a missing country.
- Before saving an edit, check that the employee still exists. The service creates a new employee when the ID is missing.
- ASP.NET form helpers add their own error classes. Garden forms need `aria-invalid` and `spk-error` instead.

## Technical Context

**Language/Version**: C# on .NET 11; TypeScript 6; React 19
**Primary Dependencies**: `WebSpark.Bootswatch` 5.4.0; Tailwind CSS 4; Vite 8. Bootstrap leaves the `client/` workspace.
**Storage**: Existing in-memory database; one theme cookie
**Testing**: MSTest, Vitest, Playwright with axe
**Target Platform**: Existing ASP.NET Core site, on IIS and in Docker
**Constraints**: No theme or font requests to other sites; identical markup across themes

## Operating Context and Expected Mechanisms

```yaml
operating_context:
  expected_scale: "small public demo"
  expected_frequency: "per request"
  execution: operator-driven
  human_review_acceptable: true
expected_new_mechanisms:
  states: 1            # theme cookie
  runtime_settings: 0
  endpoints: 2         # /react/ and /Garden
  persistent_stores: 0
  caches: 0
  background_workers: 0
```

**Deviations**: None.

## Expected Change Surface

```yaml
expected_change_surface:
  - {path: "client/apps/", change: "modify", why: "Two apps become one"}
  - {path: "client/themes/", change: "add", why: "Tailwind themes"}
  - {path: "client/tests/directory.spec.ts", change: "modify", why: "Run by theme instead of by app"}
  - {path: "UISampleSpark.UI/Extensions/ReactDemoExtensions.cs", change: "modify", why: "Serve one app, add redirects and the theme link"}
  - {path: "UISampleSpark.UI/Pages/Garden/", change: "add", why: "Server-rendered garden"}
  - {path: "UISampleSpark.UI/UISampleSpark.UI.csproj", change: "modify", why: "Package reference and client build inputs"}
  - {path: "UISampleSpark.UI/Views/", change: "modify", why: "Menu, home page and pattern counts"}
  - {path: "UISampleSpark.Core/", change: "modify", why: "Total employee count"}
  - {path: "UISampleSpark.UI.Tests/", change: "modify", why: "Contract, route and garden tests"}
  - {path: ".github/workflows/test-build.yml", change: "modify", why: "Missing triggers"}
  - {path: ".knowledge/", change: "modify", why: "New ADR and the shared React guide"}
  - {path: "MakeBoldSolutions/NuGet: eng/themes, src/WebSpark.Bootswatch", change: "modify", why: "Contract, generated stylesheets and Make Bold"}
```

## Constitution Check

| Principle | Result |
| --- | --- |
| 3. Full code analysis | Pass. New code uses the existing analyzer settings. |
| 5 to 7. Repository, DTOs and dependency injection | Pass. Garden pages use services, unlike the older `/EmployeeRazor` pages. |
| 9. Educational security scope | Pass. Theme names are checked against a known list, and forms use anti-forgery tokens. |
| 10. MSTest | Pass. |
| 13, 18. Documentation and accurate copy | Needs care. Pattern counts and React copy change in phase 3. |
| 16. AI artifacts outside source folders | Pass. This plan is in `.devspark.work/`. |
| 19. Genuine fixes | Pass. Failing themes are fixed or left out, not exempted from checks. |

## Context Resolution

```yaml
context_resolved:
  - {id: decisions-ADR-004, kind: decision, via: direct, hop: 0, reason: "Its separate-markup rule is replaced"}
  - {id: decisions-ADR-005, kind: decision, via: direct, hop: 0, reason: "Sets the .NET 11 platform and package alignment"}
  - {id: guides-SHARED_REACT, kind: knowledge, via: direct, hop: 0, reason: "Describes the two apps, routes and tests that change"}
```

ADR-004, ADR-005 and the shared React guide were added today and are in `.knowledge/index.json` since phase 0.

## Risks

| Risk | Response |
| --- | --- |
| A generated stylesheet misses rules that depend on Bootstrap's nesting | Test it in phase 1 with Sketchy, which has unusual rules |
| Stock themes fail contrast | Check candidates in phase 2, before choosing the two for release |
| Theme changes are slow because each needs a package release | Preview with a local package build; release themes in batches |
| Merging the apps loses a feature | Keep the existing browser tests and run them under both frameworks |

## Next step

Start phase 5.

Open items for the next `WebSpark.Bootswatch` release:

- FR-023: without JavaScript, pages always use light colors. The themes need dark rules for `prefers-color-scheme` when `data-bs-theme` is not set.
- Brite animates its buttons even when the visitor asks for reduced motion.
