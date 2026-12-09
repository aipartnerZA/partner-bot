# Partner Bot — Admin Dashboard UI/UX

**Status:** Design only · **Scope:** V1 · **Build:** CHK-005 (data), CHK-006 (session), CHK-007 (UI), CHK-009 (deployment verification)

[Root SPEC](../../SPEC.md) governs the architecture, permissions and scope; this document defines the dashboard presentation and System Health data contract. [CHECKPOINTS](../../CHECKPOINTS.md) owns implementation status and evidence.

## 1. The front panel

**Surface: Monitor.** The first screen answers one question: “How much room does the machine running Partner Bot have?” Use a single, left-aligned instrument panel with three ruled rows, readable figures and a simple horizontal meter in each row. Give Storage prominence through the first position, not a bigger widget. Align the meters and readings on desktop; wrap each row into a compact vertical group on a phone. The signature is the shared row rhythm, a subtle divider grid and a small three-stroke mark beside the wordmark, echoed by the three health rows. The mark is static, decorative and not a health indicator. No hero, ornamental illustration, glass, gradients, gauge dials, history graphs, technical diagnostics or separate cards competing for attention.

```text
[mark] Partner Bot                         Appearance [System ▾]  Sign out
       by AI Partner
─────────────────────────────────────────────────────────────────────────
System Health    Agents    Tasks    Infrastructure    Settings

System Health
The machine running Partner Bot.                         [Refresh]
┌──────────────────────────────────────────────────────────────────────┐
│ Storage             ━━━━━━━━━━━────────────       82 GB free        │
│                                                   of 240 GB         │
│ Memory (RAM)        ━━━━━━━━━━━━━━━────────       3.2 GB available  │
│                                                   of 8 GB           │
│ Processor (CPU)     ━━━━━━─────────────────       24% in use        │
│                                                   4 logical CPUs    │
└──────────────────────────────────────────────────────────────────────┘
Updated at 10:42
```

The numbers above illustrate the layout only. Never ship them as initial, fallback or demo values. Use “Partner Bot” as the bold wordmark and default document title; view titles append `— Partner Bot`. A small, readable “by AI Partner” credit below the wordmark on the sign-in and app shells is enough. Link just `AI Partner` to `https://aipartner.co.za/` in the same tab, with no promo banner, embedded marketing asset or tracking script. Wordmark goes to System Health when signed in.

## 2. Flow and page layout

- **Sign in:** Compact, left-aligned form in a centred, single-column shell (maximum `26rem`). Show the product name, attribution, the appearance control, and labelled Username and Password fields with `autocomplete="username"` and `autocomplete="current-password"`; allow paste and password managers. `Sign in` is the primary submit button. Keep the username on a retry; clear the password when the request finishes. Use “Signing in…” while the request is pending and prevent double submission. Show “Username or password is incorrect”, “Too many attempts. Try again shortly”, or “Sign-in is temporarily unavailable” for the corresponding API failure. No registration, onboarding wizard or remember-me option.
- **Arrival:** Every fresh successful sign-in opens System Health directly, without greeting, agent count, task count or service probes. No protected requests while the session is unconfirmed; boot shell says “Checking your session…” rather than briefly showing sign-in to a valid session. An authenticated reload respects a valid view URL, otherwise falls back to System Health. Use stable same-origin hash links (`#system-health`, `#agents`, `#tasks`, `#infrastructure`, `#settings`) with working back/forward; a fresh sign-in or expiry never restores private view data. On `401` stop polling, abort pending reads, clear protected state, show “Your session ended. Sign in again”, and focus the sign-in heading. Discard late responses from the old session/view. Sign out requires server acknowledgement or a `401` confirming no valid session; on other failure hide protected content and offer retry without presenting a successful logout. A `503` is not a `401`.
- **Navigation:** Text links in a wrapping row in normal document flow, never an icon-only sidebar, sticky overlay, or mobile drawer. `aria-current="page"` plus weight and underline for the current link. Page title and helper text sit above content. Desktop shell maximum `72rem`; comfortable reading width on narrower pages. Use Flexbox for wrapping the header and navigation. At `48rem` and up use a simple three-column row grid (label, flexible meter, right-aligned reading), `minmax(0, 1fr)` for the flexible track. Under `48rem`, stack label, meter and reading in the same order; allow controls/links to wrap at `320px`. Do not use CSS ordering that changes focus or reading order. No viewport-height locks.

| View | Behaviour |
| --- | --- |
| **System Health** | Exactly three readings: Storage, Memory (RAM), Processor (CPU), plus freshness and Refresh. Never request agent, task or infrastructure data for this view. |
| **Agents** | Read-only, paged table: name, enabled state, created/updated timestamps. Empty: “No agents registered.” |
| **Tasks** | Read-only recent-task table with job details, status, creation/completion and outcome from the real API. `Run Test Job` submits one `system.ping`, disables while submitting and follows its returned ID through completion. Show pending, success (`pong`) or safe failure. Do not silently retry a timed-out mutation; prompt to check recent Tasks before another submission. Empty: “No tasks yet.” |
| **Infrastructure** | Postgres, Redis, BullMQ and Worker states with text labels and safe reasons. `Refresh` and visible-only polling. These checks are technical and never share a summary badge with machine health. |
| **Settings** | Read-only environment and available versions. No fake controls. Appearance is in the shared shell, not an app setting. |

## 3. Health information and copy

| Row | Main and supporting copy | Meter and caution |
| --- | --- | --- |
| **Storage** | `82 GB free` / `of 240 GB`. Represents one configured filesystem on the host (normally the one holding application data), never every drive added together. | Fill is the **unavailable** share, `1 − available_bytes / total_bytes`; it includes space reserved by the OS. Below 10% available, add “Low storage space”. |
| **Memory (RAM)** | `3.2 GB available` / `of 8 GB`. Available means memory Linux estimates it can give to applications without swapping, not raw unused RAM. | Fill is `1 − available_bytes / total_bytes`. Below 10% available, add “Low available memory”. |
| **Processor (CPU)** | `24% in use` / `4 logical CPUs`; singular when count is 1. One short sample across all host processors. | Fill is the measured usage share. Do not diagnose an overloaded machine from a single sample. |

Format capacities from bytes with locale-aware decimal GB (`10^9` bytes), up to one decimal (use MB below 1 GB; use “Less than 1 MB” for nonzero sub-MB values). Round processor usage to whole percent. Compute warnings and meter values from unrounded measurements. A meter and visible text describe the same data; convey warning in words, never just colour. Do not invent a global “Healthy” state or expose load average, per-core charts, swap, temperature, IP, mount paths, uptime, process tables or telemetry export.

| State | What the user sees |
| --- | --- |
| Initial loading | Keep all row labels and layout in place; say “Checking system health…” and show no meter or placeholder value until data arrives. No animated skeleton. |
| Individual reading missing | Only that row says “Unavailable” and has no meter. If CPU is warming up use “Measuring…”; if its usage cannot be measured the logical CPU count can still render if independently valid. Other readings render normally. |
| Refresh | Keep reading positions and focus; prevent overlapping requests. Show “Refreshing…” without clearing the current reading. After a response show its time, not the time of the current render. |
| Refresh failure | After a transport/dependency error mark last-known readings “Last reading · HH:MM”; never label them live. Hide readings more than 30 s old, and if nothing remains say “Couldn’t refresh system health. Try again.” A successful response with an unavailable metric replaces that row’s previous value. |

Render `checked_at` as a local-time `<time datetime="…">` with the full date/time accessible on demand; handle age from valid sample timestamps (and monotonic elapsed time in the page). Refresh immediately on arrival and when a hidden tab becomes visible. Poll every 10 s only on the active, visible view; it also applies to Infrastructure and to following a test job on Tasks. Use one in-flight read per view, a 5 s request timeout and backoff to 20 s then 60 s after failures until a successful response resets cadence. Manual refresh resets the wait and uses the same request guard. Timer/requests stop when hidden, on view change, and at logout/expiry; re-check the session on return if its expiry has passed. A polite status node announces meaningful state changes, not the clock or every numeric tick. No service worker, local telemetry history or persistent dashboard data.

## 4. Measurement contract (CHK-005)

`GET /api/admin/system-health` is a protected, same-origin, read-only request with `Cache-Control: no-store`. It reports the **Linux machine running Partner Bot** (the Linux guest if Partner Bot is installed in a VM), never the computer viewing the page. It does not probe services or enqueue work. A valid session plus any missing readings still returns `200` with explicit per-reading states; return `401` on no valid session and `503` if the existing session authentication dependencies cannot validate it. Response contains only the following shape; sample values here are illustrative:

```json
{
  "checked_at": "2026-11-22T08:42:00Z",
  "storage": {"status": "available", "available_bytes": 82000000000, "total_bytes": 240000000000},
  "memory": {"status": "available", "available_bytes": 3200000000, "total_bytes": 8000000000},
  "cpu": {"status": "available", "usage_percent": 24, "logical_cpu_count": 4}
}
```

`checked_at` is the UTC completion timestamp for the latest collection attempt, or `null` before the first attempt. `status` is `available`, `unavailable`, or (CPU only) `warming_up`. Capacity fields are nullable non-negative integer bytes, both null when unavailable; `available_bytes` cannot exceed a positive `total_bytes`. CPU usage is nullable `[0,100]`, and count is independently nullable positive integer. No raw path, hostname, device, counters, OS errors or environment leaks.

- **Storage:** Python `os.statvfs` on one operator-configured, trusted local directory (`SYSTEM_HEALTH_STORAGE_PATH`, unset by default); use `f_bavail × f_frsize` and `f_blocks × f_frsize`. In Compose, mount only a dedicated empty directory on the intended host filesystem into the API container as a read-only bind; disable auto-creation of the host bind source, require that the configured path is the expected mount destination in the container, and verify it lies on the intended host filesystem at deployment. Leave values unavailable if unconfigured, unreadable or invalid; never fall back to `/` inside a container. Do not expose configurable paths over HTTP. No whole-host mount, privileged mode, Docker socket or host PID namespace.
- **Memory:** `MemTotal` and `MemAvailable` from Linux `/proc/meminfo`, converted from kernel KiB to bytes. Missing or invalid `MemAvailable` is unavailable, not `MemFree` or a cgroup guess.
- **CPU:** Read Linux `/proc/stat` twice, across consecutive sampler ticks; report `100 × (total_delta − idle_delta) / total_delta`, where total sums `user`, `nice`, `system`, `idle`, `iowait`, `irq`, `softirq` and `steal` (not the already-accounted `guest` fields), and idle sums `idle` and `iowait`. This is a short-window estimate; missing/invalid/reset counters, zero delta or a changed CPU set invalidate the window. Read online logical CPU count from the `cpuN` rows, not physical core count or process affinity.
- **Trust and cost:** Verify the API's `/proc` views are host-wide on the supported Linux deployment before enabling these two readings with `SYSTEM_HEALTH_HOST_PROC=true` (default `false`); if the runtime virtualises/remaps them or host scope is unproven, leave them unavailable. Both settings are API-only. No new host agent or dependency. One API-lifespan sampler per process, about every 5 s, off the request path. Collect independently with bounded waits; at most one operation in flight per probe and no unbounded queue if a read hangs. Snapshot in memory only, not Postgres or Redis; cease sampling on shutdown. If the sampler has published no newer attempt for 15 s, serve its timestamp but no old numeric values. Verify counters against the Linux host in CHK-005/009; CPU is a windowed estimate, not an exact match to a tool sampling a different window.

## 5. Visual system and theme contract

**Dark: slate after midnight, bright signal blue. Light: white, soft green-grey surfaces and deep jade.** Same hierarchy and spacing, no duplicated layout. Keep colour values in semantic CSS custom properties; components consume roles, not hex values, and no light/dark-specific component overrides are needed for base styling.

| CSS token | Light | Dark | Role |
| --- | --- | --- | --- |
| `--canvas` | `#FFFFFF` | `#090E18` | App background |
| `--surface` | `#F4F8F6` | `#111A29` | Front panel and subtle surfaces |
| `--ink` | `#16251F` | `#EFF5FF` | Primary text and figures |
| `--ink-muted` | `#53665E` | `#A3B3CA` | Secondary labels, attribution, timestamps |
| `--rule` | `#D7E4DE` | `#29384E` | Decorative panel and row rules; never the only control boundary |
| `--control-edge` | `#62796D` | `#637894` | Input borders and meter track boundary when needed |
| `--accent` | `#076B59` | `#5DAAFF` | Links, focus, meter fill, primary action |
| `--on-accent` | `#FFFFFF` | `#08111D` | Text on primary action |
| `--accent-wash` | `#E3F1EB` | `#172A43` | Selected and hover backgrounds |
| `--warning` | `#8A480D` | `#FFC178` | Low resource or stale text |
| `--danger` | `#A02A36` | `#FF9EAA` | Errors and failure text |

Use **Sora** 600 for the wordmark, view titles and prominent values; **DM Sans** 400/500/600 elsewhere. Tabular lining numerals on readings and timestamps. Use `system-ui, sans-serif` fallback, same-origin WOFF2 assets and include the fonts’ redistribution licences. Fonts must not block reading (`font-display: swap`) and never require a third-party request. Brand `1.375rem`, H1 `clamp(1.75rem, 3vw, 2.375rem)`, value `1.375rem`, body `1rem / 1.5`, secondary text at least `0.875rem`. Use a `4/8/12/16/24/32/48` spacing scale expressed in rem, radii `8px` for controls and `12px` for the panel, restrained one-pixel rules and no ornamental shadows. Page gutters `1rem` at narrow widths and `2rem` at wide widths.

**Appearance control:** one labelled native select: `System`, `Light`, `Dark`, visible before and after login. Default System follows `prefers-color-scheme` including live OS changes; explicit values override it. Apply `color-scheme` to the root and declare supported schemes in the document head so native controls and initial canvas match. Read the validated non-sensitive `partner-bot.appearance` preference in a minimal same-origin head initializer before the main stylesheet (no relaxed CSP). Use a root `data-theme` override and CSS media fallback; the head meta alone is not sufficient to override author CSS. Store only `light`/`dark`; clear it for System. If storage is blocked, apply changes for the current page and fall back to System on reload without breaking sign-in. Logout preserves only the appearance preference, never credentials or data. No theme animation.

## 6. Frontend and accessibility acceptance

- Plain semantic HTML, one plain stylesheet, small vanilla JavaScript. CSS custom properties, Grid/Flexbox, normal responsive queries; no Tailwind, CSS framework/preprocessor, framework runtime, chart package, build step or CDN. Same-origin assets only. A `<noscript>` message explains sign-in needs JavaScript.
- Use main/nav/header landmarks, one view heading, a skip link, named buttons and real labels. On deliberate navigation focus the new main heading; do not reset focus during polling. All controls keyboard reachable at `44×44` CSS px minimum. Style `:focus-visible` with a `2px` outline and offset (at least 3:1 against adjacent colours); use contrast of at least 4.5:1 for normal text and 3:1 for meaningful UI boundaries. Respect forced colours and `prefers-reduced-motion`; nothing essential depends on transition, hover or colour.
- Use a labelled native `<meter>` for a bounded reading (not task `<progress>`); give it a distinct accessible name appropriate to its fill direction, e.g. “Storage used or reserved”. Keep the visible value and unit as text and use simple CSS rather than requiring browser-specific meter decoration. Missing values never create an empty meter implying zero. Keep selection enabled for readings, timestamps, IDs, results/errors, attribution links and editable content even when disabling accidental selection on app chrome. Use native table semantics and scroll only a labelled table region if needed; wrap long IDs safely. No horizontal scrolling of the page at `320px` or equivalent zoom.
- CHK-007 starts by witnessing sign-in → System Health → expiry/logout with real data before polishing the secondary views. Use both themes at desktop (`1440px`) and narrow (`390px`, `320px`) widths, keyboard-only and screen-reader spot check, 200% zoom, forced colours and reduced motion. Verify System/Light/Dark persistence, live OS changes in System, initial colours on reload, storage-denied fallback, all three real readings and partial/stale/error/recovery, hidden-tab poll stop, honest measurements, no fake data or third-party asset requests. Then witness actual Tasks `pong` and real Infrastructure states, with all remaining screens. Save observations and evidence under the existing checkpoint, not a second checklist.

Implementation references: [Chrome Modern Web Guidance](https://github.com/GoogleChrome/modern-web-guidance) (`dark-mode`, `dark-mode-toggle`, `autofill-sign-in-form`, `css-layout`, `accessibility`), [HTML meter](https://developer.mozilla.org/en-US/docs/Web/HTML/Reference/Elements/meter), and [Linux proc documentation](https://docs.kernel.org/filesystems/proc.html). Borrow only restrained surface hierarchy from Linear as a reference; the three-line front panel, colour palettes and type are Partner Bot’s own.
