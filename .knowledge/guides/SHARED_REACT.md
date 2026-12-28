# React app and themes

The compiled React demo is one app at `/react/`. Bootstrap and Tailwind themes restyle it without changing its HTML. BootstrapSpark and TailwindSpark remain independent reference repositories; this feature does not change them. The original React 18 CDN/Babel example remains at `/EmployeeReact`.

## Routes and responsibilities

| Route | Responsibility |
| --- | --- |
| `/react/` | The React 19 app. `?theme=<id>` picks a theme. |
| `/react/bootstrap/`, `/react/tailwind/` | Permanent redirects to `/react/` with a theme from that framework |
| `/api/employee` | Existing .NET employee CRUD |
| `/api/department` | Shared .NET department queries and CRUD |
| `/api/integrations/joke` | Server-owned programming-joke integration |

Every data request from the app goes through the .NET service. The browser does not access EF Core, read JSON snapshots, or call third-party APIs directly. Department mutations use `IDepartmentService`, validate names and descriptions, reject duplicate names, and prevent deletion of assigned departments. The legacy demos retain their original enum-based department choices; the compiled app reads all available departments from the API.

`client/` is a private npm workspace. `@makeboldspark/core` owns the HTTP client, Zod wire contracts, employee validation, directory service, and versioned cache primitives. `@makeboldspark/react` owns data loading, filtering, pagination, mutation state, form validation, native-dialog focus restoration, the host color preference, and integration state.

`client/apps/directory` owns the markup. It uses only `spk-` class names, imports no stylesheet, and shows state with HTML attributes such as `aria-current` and `aria-invalid`.

## Themes

A theme is one stylesheet for the `spk-` classes. `SpkThemeCatalog.cs` lists the themes on offer.

| Framework | Source | Served from |
| --- | --- | --- |
| Bootstrap | The `WebSpark.Bootswatch` package. Make changes in the MakeBoldSolutions/NuGet repository. | `/_content/WebSpark.Bootswatch/themes/<id>/spk.min.css` |
| Tailwind CSS | The `WebSpark.TailwindThemes` package, from the same repository | `/_content/WebSpark.TailwindThemes/themes/<id>/spk.min.css` |

Both packages also hold the same contract: every `spk-` class and `--spk-` variable, in `themes/spk-contract.json`. Tests fail if a theme misses part of it, or if the app uses a class that is not in it.

ASP.NET Core adds the theme's stylesheet link when it serves `/react/`, so the page is styled from the first paint. `?theme=` wins over the `spk-theme` cookie, and unknown names are ignored. The picker swaps the stylesheet without a reload.

The server-rendered pages in `UISampleSpark.UI/Pages/Garden` use the same classes, themes and cookie. They work without JavaScript, and then light or dark follows the system setting. Every theme must therefore repeat its dark tokens in `@media (prefers-color-scheme: dark)` for `:root:not([data-bs-theme])`. Write their form fields by hand, because ASP.NET's input and validation tag helpers add class names that are not in the contract.

To add a theme:

1. Make it in the MakeBoldSolutions/NuGet repository. See `eng/themes/README.md` there. Release the package, then update it here.
2. Tailwind themes appear in the picker by themselves. Add a Bootstrap theme to `SpkThemeCatalog.cs`.
3. Add the theme's id to `client/tests/themes.ts` and run the browser tests. They check contrast in light and dark, keyboard focus and small screens.

Employee data uses a thirty-second in-memory cache, never localStorage. Mutations invalidate it and update the view from the .NET response. Refresh refetches the directory. The intentional `mbs-theme` preference is shared with the existing host; no utility scans or clears another application's storage.

## Run and verify

Requires the repository's .NET 11 SDK and Node.js 24.15+ or 26+.

From the repository root:

```powershell
dotnet run --project UISampleSpark.UI --no-launch-profile --urls http://localhost:5080
```

The normal .NET build installs the workspace from its lockfile and builds the app. Open `http://localhost:5080/react/`. Existing API-key settings still apply; the .NET host supplies its existing HttpOnly demo cookie. Use HTTPS when API-key protection is enabled.

For frontend hot reload, run .NET and then, from `client/`:

```powershell
npm ci
npm run dev
```

Open `http://localhost:5173/react/directory/`. Start .NET first, because Vite copies the theme from it. Vite sends data, theme, font and image requests to the .NET host on port 5080. Set the server-side development variable `DOTNET_API_URL` to point it at another local .NET address. To test protected endpoints in Vite, use a local HTTPS .NET target and valid local TLS setup; do not put API keys in Vite variables or browser storage. Existing server configuration can disable the sample API-key gate for an isolated local development session.

From `client/`:

```powershell
npm run check
npm run test:coverage
```

For browser tests, first build Release from the repository root, then run:

```powershell
dotnet build --configuration Release
cd client
npx playwright install chromium
npm run e2e
```

Playwright starts the built .NET app, uses a test-only environment override for the existing demo API-key gate, and runs the same tests for every theme against real employee endpoints. It covers CRUD, validation, filters, paging, themes, responsive layouts, keyboard dialogs, shared data, and error recovery. Integration failure rendering is stubbed at the same-origin endpoint; .NET integration tests independently verify provider normalization, caching, and sanitized failure responses.

Build output lives in the ignored `UISampleSpark.UI/wwwroot/react/` directory and is included in .NET publish. Each build clears it first. Source is discovered separately from generated asset hashes, so a frontend rebuild cannot leave stale asset paths in the .NET build. `SkipClientBuild=true` is available to tooling that has already prepared assets; a normal build does not require this override.

## Third-party integration boundary

`IJokeClient` and `JokeClient` implement the first integration. Its destination is fixed on the server: JokeAPI's single-part Programming endpoint with safe mode. The client does not accept an upstream URL, follow redirects, or forward browser credentials, cookies, or headers. It uses an eight-second timeout, a 64 KiB response limit, response-shape validation, and a five-minute server cache. Upstream transport or payload failures return sanitized RFC 7807 responses (502); timeouts return 504. The endpoint uses the same API-key filter and per-IP rate limiter as employee endpoints.

Additional providers should receive their own typed client/interface, normalized DTO, and named `/api/integrations/...` endpoint. Configure any credentials through .NET User Secrets or server environment variables. Keep provider URLs, credentials, validation, timeouts, caching policy, and error translation on the server. The React packages consume only the normalized .NET contract.

This remains the existing educational app: the employee database is in memory, the API-key gate is a demo mechanism, and there is no user sign-in.
