# Shared React demos

The compiled React demos live in UISampleSpark. BootstrapSpark and TailwindSpark remain independent reference repositories; this feature does not change them. The original React 18 CDN/Babel example remains at `/EmployeeReact`.

## Routes and responsibilities

| Route | Responsibility |
| --- | --- |
| `/react/bootstrap/` | React 19 and Bootstrap 5 table/form presentation |
| `/react/tailwind/` | React 19 and Tailwind CSS 4 card presentation |
| `/api/employee` | Existing .NET employee CRUD |
| `/api/department` | Shared .NET department queries and CRUD |
| `/api/integrations/joke` | Server-owned programming-joke integration |

Every data request from either new client goes through the .NET service. The browser does not access EF Core, read JSON snapshots, or call third-party APIs directly. Department mutations use `IDepartmentService`, validate names and descriptions, reject duplicate names, and prevent deletion of assigned departments. The legacy demos retain their original enum-based department choices; the compiled applications read all available departments from the API.

`client/` is a private npm workspace. `@makeboldspark/core` owns the HTTP client, Zod wire contracts, employee validation, directory service, and versioned cache primitives. `@makeboldspark/react` owns data loading, filtering, pagination, mutation state, form validation, native-dialog focus restoration, the host color preference, and integration state.

The applications own their markup, components, and framework styling. Brand colors and self-hosted font references live in `client/brand.css`. Bootstrap maps these tokens to Bootstrap variables; Tailwind maps them through `@theme`. Each app is a separate document, so Bootstrap styles and Tailwind Preflight do not share a page.

Employee data uses a thirty-second in-memory cache, never localStorage. Mutations invalidate it and update the view from the .NET response. Refresh refetches the directory. The intentional `mbs-theme` preference is shared with the existing host; no utility scans or clears another application's storage.

## Run and verify

Requires the repository's .NET 10 SDK and Node.js 24.15+ or 26+.

From the repository root:

```powershell
dotnet run --project UISampleSpark.UI --no-launch-profile --urls http://localhost:5080
```

The normal .NET build installs the workspace from its lockfile and builds both apps. Open `http://localhost:5080/react/bootstrap/` or `http://localhost:5080/react/tailwind/`. Existing API-key settings still apply; the .NET host supplies its existing HttpOnly demo cookie. Use HTTPS when API-key protection is enabled.

For frontend hot reload, run .NET and then, from `client/`:

```powershell
npm ci
npm run dev:bootstrap
# Or, in another terminal:
npm run dev:tailwind
```

Vite runs on ports 5173 and 5174. Its only data proxy is `/api` to the .NET host on port 5080. Set the server-side development variable `DOTNET_API_URL` to point it at another local .NET address. To test protected endpoints in Vite, use a local HTTPS .NET target and valid local TLS setup; do not put API keys in Vite variables or browser storage. Existing server configuration can disable the sample API-key gate for an isolated local development session.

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

Playwright starts the built .NET app, uses a test-only environment override for the existing demo API-key gate, and exercises both presentations against real employee endpoints. It covers CRUD, validation, filters, paging, themes, responsive layouts, keyboard dialogs, shared data, and error recovery. Integration failure rendering is stubbed at the same-origin endpoint; .NET integration tests independently verify provider normalization, caching, and sanitized failure responses.

Build output lives in ignored `UISampleSpark.UI/wwwroot/react/{bootstrap,tailwind}/` directories and is included in .NET publish. Source is discovered separately from generated asset hashes, so a frontend rebuild cannot leave stale asset paths in the .NET build. `SkipClientBuild=true` is available to tooling that has already prepared assets; a normal build does not require this override.

## Third-party integration boundary

`IJokeClient` and `JokeClient` implement the first integration. Its destination is fixed on the server: JokeAPI's single-part Programming endpoint with safe mode. The client does not accept an upstream URL, follow redirects, or forward browser credentials, cookies, or headers. It uses an eight-second timeout, a 64 KiB response limit, response-shape validation, and a five-minute server cache. Upstream transport or payload failures return sanitized RFC 7807 responses (502); timeouts return 504. The endpoint uses the same API-key filter and per-IP rate limiter as employee endpoints.

Additional providers should receive their own typed client/interface, normalized DTO, and named `/api/integrations/...` endpoint. Configure any credentials through .NET User Secrets or server environment variables. Keep provider URLs, credentials, validation, timeouts, caching policy, and error translation on the server. The React packages consume only the normalized .NET contract.

This remains the existing educational app: the employee database is in memory, the API-key gate is a demo mechanism, and there is no user sign-in.
