# Web front end

The front end is plain HTML, CSS and browser JavaScript without modules or a
build step. The pages live in `ekte/web/static/v2/` and share one header (`nav.js`;
its version link comes from the server, which writes `data-version` and `data-changelog`
onto `<header class="znav">` in `caching.stamp_version`), the report renderer
(`report.js`), the theme switch (`theme.js`) and the styles (`tokens.css`, `ekte.css`,
`fields.css`, `report.css`, `perf.css`). Shared scripts are served from the root:
`lang.js` (language switch), `locales.js` (translation data), `i18n.js` (finding
translations), `icons.js` (including the ekte logo), `secretfield.js` and
`perf.js` (performance charts).
On phones (≤ 600 px, #231) the header is two rows: the logo with the version,
one **Display settings** button (a disclosure, `aria-expanded` /
`aria-controls`) and the accessibility link, then the section links. The
button opens the theme, motion and language switches in a popover under it
(Escape or a click outside closes it, Escape returns the focus to the button);
on wider screens the button is hidden and the switches sit in the row.
Rows that scroll sideways (the section links, a primary tab bar of five or
more tabs, which never wraps) fade at the edge that hides more
(`EkteScroll.fade`, `.scroll-x.fl` / `.fr`).
Every page follows **one template** (#230): `<main>` holds, in this order,
the `.hero`, the page notice (`.znote#note`, History's `#fresh`, the
Monitors' master-key bar), the `.toolbar` (the filter panel and, in a
`.tool-row`, the page's own actions: Knowledge's Export, the Monitors' API
key storage) and the content (a `.tab-card` whose first child is the primary
tab bar, Analytics included, or the page's cards). `ekte.css` spaces the
blocks with one gap (`--s-5`, 24 px; an empty or visually hidden live
region takes none; no block sets a margin of its own) and pads every card,
the filter panel and the page notice by one `--pad` (24 px, 18 px on
phones), so text in the column starts at two x positions: the hero's and
the cards' content. Actions sit in an `.actions` row (`ekte.css`): each
button as wide as its label, right-aligned, at most one primary and it
comes last; a destructive action is a plain `.btn.danger` beside it. On
phones (below 600 px) each button is a full-width row of its own, stacked in
DOM order (CSS never reorders them, so reading and focus order match what is
shown). Otherwise only the audit's Start audit (`.cta`) spans the width.
Every color of the v2 UI, in both themes, is a token in `v2/tokens.css`
(written once as `light-dark(<light>, <dark>)`); all other v2 styles, pages and
scripts use `var(--…)` only, never a literal color.

Every other design value is a token too, in the one block of `v2/ekte.css`
between `tokens:begin` and `tokens:end`: the type scale (`--t-2xs` 11 px …
`--t-2xl` 26 px, `--t-hero`, `--t-display`), letter-spacing (`--track-*`),
the uppercase label (`--label-size`, `--label-weight`, `--track-label`),
spacing (`--s-0` 2 px, then `--s-1` … `--s-7` in 4 px steps: 4, 8, 12, 16,
24, 32, 48 px), radius by role (`--r-2xs` chart keys,
`--r-xs` chips and code, `--r-sm` controls, `--r-md` inner panels, `--r-lg`
page cards, `--r-pill`), control heights (`--h-sm` 32, `--h-md` 40, `--h-lg`
48 px) and motion (`--dur-*`, `--ease-*`). A field or button takes its height
from its context's `--field-h` / `--btn-h` (default `--h-md`) as a minimum;
the audit form sets `--h-lg`, dense rows `--h-sm`. `chartmotion.js` reads its
timings from the `--dur-*` tokens at run time. `tests/test_web_design_tokens.py`
fails on a literal font size, letter-spacing, radius, duration or easing
anywhere under `ekte/web/static` (CSS, `<style>` blocks, style attributes and
CSS in scripts) outside that block, on an uppercase label without the label
tokens, on an unknown token and on a timing constant in a script. It also
fails on a px, em or rem value in any `margin`, `padding` or `gap` (issue
332): use a spacing token, `0`, `auto`, a percentage, a `calc()` of tokens
(`calc(-1 * var(--s-2))` for a negative offset, `calc(2 * var(--s-7))` for
room beyond 48 px) or a local custom property that is itself set from the
scale (`--pad`). A new value between two steps rounds up (6 → 8, 10 → 12,
14 → 16). Where spacing feeds a geometry (an indent under an icon, a column
that holds buttons and their gaps), write that geometry from the same tokens
so the two cannot drift apart. The same check covers offsets
(`top`/`right`/`bottom`/`left`, `inset`, `outline-offset`, `vertical-align`,
`transform` translations), `background-position`, grid tracks and flex bases
(issue 349): a focus ring sits `--s-0` out, a popover `--s-2` below its
button; a track or base over 48 px is a multiple of `--s-4`
(`calc(17 * var(--s-4))`); a value that is really the size of something else
is written through that size, a local custom property (the switch's
`--sw-w` / `--sw-h` / `--sw-knob` give the knob's inset and travel; `--dot`,
History's `--cv` chevron column). An icon's baseline nudge may be in `em`. A
select's chevron is placed from its field's padding: the rule sets `--chev`
(triangle size) and `--chev-pr` (right padding), pads with
`var(--chev-pr)` and positions both triangles `--s-2` clear of the text, so
a page that changes the padding writes `var(--chev-pr)`, never a position;
`tests/a11y/test_control_sizes.py` fails when a rendered field, select or
button is not 32, 40 or 48 px tall.

Every number, unit, count and relay name a page shows goes through
`v2/fmt.js` (`window.EkteFmt`, loaded on every page right after `/i18n.js`):
`num`, `unit` / `parts` (locale grouping, a space before the unit, the same
decimals per unit: "1,300 ms", "12.5%", "4.2 tok/s"), `delta`, `unitName`
(written out for axis captions: "milliseconds"), `runs` / `requests` /
`models` ("1 run", "1,300 runs"), `elapsed`, `duration`, `bytes` and
`relay` (the server's relay label, cut in the middle with "…" past 40
characters, the full name in the title and for screen readers). Every page's
`Tf(zh, en, vars)` fills its placeholders with `EkteFmt.fill`, so a number in
a sentence is grouped too ("{n} runs"), except right after `#` (an id: "run
#42"). The server names relays one way everywhere (`history_api.relay_labels`:
a saved name, else the host, host and path when several share it), the
Analytics series included. `tests/test_web_formatters.py` fails when a page
does not load `fmt.js`, fills placeholders itself, glues a unit to a number,
shows `String(Math.round(…))` or breaks names with `<wbr>` (CSS and SVG values
are exempt; a reviewed exception carries `// fmt-ok: <reason>`).

**Tabs** (`tabs.js` for behaviour, styled in `ekte.css` only) have two
levels: a primary bar `<div class="tabs" role="tablist">` (sunken rail, the
selected tab a raised surface pill; every tab has an icon,
`<span class="pico" data-icon="…">`, which `icons.js` fills on every page)
and a secondary bar `<div class="tabs sub">` inside a tab's panel (text tabs,
the selected one underlined). Up to four primary tabs share the rail equally,
five or more take their label's width. A count in a tab is
`<span class="tab-count">` (`.live` while work is under way). A choice inside
a panel (`.seg`, `.seg.radio`, `.chips`) shows its selection as a
primary-tint wash with a primary border; a solid primary fill is for a view's
one main action. `tests/test_web_tabs.py` fails on a page that styles tabs
itself, a tablist that is neither level, a primary tab without an icon or a
count of another kind; `tests/a11y/test_tab_levels.py` measures the three
looks and the equal widths in both themes.

Every verdict, score and grade is shown on **one scale**, `ekte/risk_scale.py`:
the risk levels clean / low / medium / high (plus inconclusive) with one word
("Consistent", "Mostly consistent", "Deviations found", "Likely substituted",
"Insufficient signal"), one colour family and token (`good` `--success` = the
brand green, `fair` `--fair` olive, `warn` `--warning`, `bad` `--danger`), one
web icon and one CLI mark; grade letters sit on the same steps (`GRADE_LEVEL`)
and a score has the grade of `scoring.GRADE_THRESHOLDS`. The CLI, the reports,
the alerts and the API's colour families read it; the web UI's copy is
`EKTE_I18N.risk(level)`, `gradeStep(letter)` and `scoreStep(score)` in
`i18n.js`. `tests/test_risk_scale.py` fails when that copy, a translation of a
word or the colours (contrast, distance between steps, `--success` =
`--primary`) drift, or when a page or module keeps a risk map or score
thresholds of its own. Info blue (`--info`, family `sky`) is for information,
never a verdict.

Three more shared components live in `ekte.css` (issue 227). The **Table**
is `<table class="tbl">` (one density for every table; `.n` numbers,
`.sub` a muted sub-value); see **The Table component** below for how a table
is drawn, sorted, filtered and given columns. The **Disclosure** is a button and a region
(`.disclosure`, `aria-expanded`, `aria-controls`; `.lead` puts the chevron
first in a list; `.disclosure-box` frames it, `.add` dashed); a page that has
no handler of its own marks the button `data-disclosure` and loads
`disclosure.js` (`EkteDisclosure.html()` builds the markup). The
**EmptyState** is `.empty` (`EkteNotice.empty(text, { icon, action })`).
`tests/test_web_components.py` fails on a table without `.tbl`, table layout
outside `ekte.css`, a native `<details>`, a disclosure button without its
ARIA, the old empty-state classes and negative offsets in History's header.

### The Table component

`v2/datatable.js` (`window.EkteTable`, issue 320) draws every table of the UI
from a spec; its styles are in `ekte.css`. Every table gets the **base
layer**: `<table class="tbl">` with a `<caption>` (visible, or `sr-only`),
inside a scroll box `.tscroll` that is a focusable region named by the caption
(`role="region" tabindex="0" aria-labelledby`), so a keyboard can scroll a
wide table and a screen reader lists it by name; number cells are `.n`; an
empty state when no row is left. Each other layer is switched on by the spec:

- **Sort**: a column with `value(row)` gets a header sort button
  (`button.sortb[data-sort="<id>:<col>"]`, `th[aria-sort]`). A click cycles the
  column's first direction (`first`, default descending), the other one and
  the table's own order; the sort is stable and a missing value sorts last;
  the focus stays on the button and `status(text)` announces the order.
- **Filter**: `spec.filters` (`search` or `select`) builds a row of the shared
  fields above the table and "Showing n of N" (a status). They narrow the rows
  the page loaded, with no request; a table never repeats a filter of the
  page's filter panel.
- **Columns**: `base` (always shown) and `colsKey` (the others the viewer
  chose) give a **Columns** multi-select above the table: base columns ticked
  and disabled, **Show all** and **Default columns**.
- **Row details**: a column with `details(row)` is a Disclosure labelled
  `summary(row)`; every Disclosure in a table keeps its open state across
  redraws (`EkteTable.isOpen(id, region)` for a page's own markup).

The view is the URL, as everywhere: `spec.state` is `{ get, set }`,
`EkteTable.filtersState(F)` on a page with `EkteFilters` (keys declared in its
defaults), else `EkteTable.urlState()` (the page's own keys, defaults left
out, `history.replaceState`), or `memState()`. A change redraws only that
table from the rows already loaded (which came through the browser's HTTP
cache), never a request.

**Spacing** (issue 331) comes from the spacing scale, in `ekte.css` only: every
`.tscroll` box is framed (1 px `--line`, `--r-sm`); cells are `--s-3` (12 px)
top and bottom and `--s-2` (8 px) left and right, so the wide Analytics tables
fit at 1280 px; a visible caption has the same top and sides, so it lines up
with the first column. The table block (`.dtw`: filters, "Showing n of N", the
Columns row and the frame, or a bare `.tscroll`) keeps `--s-4` (16 px) from
the content before and after it (none after the last child of its
container), `--s-3` between its parts, and `--s-3` under a toggle
(`.disclosure`, `.linkbtn`) that shows it. Pages set no margin, padding or
border on a table of their own; `tests/a11y/test_tables.py` measures every
table in every tab.

**Width, labels and the pinned column** (issue 388) are `ekte.css`'s too: a
table fills its frame (no script or page sets its width or wrapping); a column
label breaks only between words, even where the container sets
`overflow-wrap: anywhere` (the report); `.tbl.pin1` keeps the first column in
view while a wide table scrolls (Analytics' `dataTable` gives every table
`dt pin1`). `--tbl-bg` is the background of the box a table sits in
(`--surface`; `--sunken` in an open `.disclosure-box`): the pinned column and
the scroll box's edge covers paint it, so neither shows as a lighter strip.

Where it is used: Analytics (every table), the Accessibility page's test steps
(sort, filters in `steps.*`, each step's details with its test names behind a
nested "Show N tests" disclosure), and the performance panel (`perf.js`): its
tables are the base layer, and a report's per-request data table sorts
(`perf.sort`; History keeps it through `EkteFilters`). The **live** panel's
table never sorts: it grows while the audit runs. History's run list is a
list, not a table: it shares only the sort button (`.sortb`, its state on
`[data-dir]`). The downloaded HTML report is a standalone file with its own
styles, outside this component. `tests/test_web_components.py` and
`tests/a11y/test_tables.py` enforce it: no `.r` number class, sort buttons
and multi-selects only from the shared scripts, and every table on every page
with its caption and named scroll box.

Messages have two shapes. The **Callout** (`.znote` in `ekte.css`) is for a
message that needs attention or action: page size for the page notice
(below), inline size for one inside a card or form, built by
`EkteNotice.callout(level, html, { role, icon })` (`notice.js`; tones info,
success, warning, critical, neutral). The **Note** (`.note`) is an inline
hint: one muted line with an icon, no box. `tests/test_web_callouts.py` fails
on a message box of a page's own (a status tint with a status border outside
`.znote`), on the removed box classes and on a page restyling `.note`.

Every v2 page but Accessibility has one **page notice** right under its hero
(`<div class="znote" id="note">`, drawn by `v2/notice.js`, styled by `.znote`
in `ekte.css`): `EkteNotice.show(el, {level, title, detail, items, actions})`
with the level `info`, `success`, `warning` or `critical` (`error` is the same
as `critical`) setting tint, border and icon. The role follows the importance
(`EkteNotice.roleFor`, #193): critical is `role="alert"`, so it is announced
at once; the others are `role="status"`, announced politely; `role: false`
sets no role, for a notice the page announces itself (History's new-runs
notice). Showing the same notice again changes nothing, so a notice redrawn
on every poll is announced once, until it says something new. The page picks the most important message
and lists the others in `items`. Audit: server unreachable / audits running /
the newest saved run / runs locally; History: history unreadable / monitor
runs paused (master key locked) or older runs still processed / run count;
Analytics: data unreadable / runs not yet in the charts or with an estimated
start time / what it is based on; Knowledge: load failure / skipped or
ignored entries / switched-off items / complete; Jobs: server unreachable /
how runs of one relay take turns (with the number of relays audited at once,
`max_parallel`); Monitors: the key status, only
when something needs doing (how keys are kept is said once, by the API key
storage setting), plus its master-key bar (`masterkey.js`), a page-size Callout
in the tone of the key's state. The history-wide numbers
come from `GET /api/history/status` (`history.status()`: run count, oldest and
newest run, rows the analytics backfill has not processed,
runs with an estimated start time).

The v2 **Audit** page configures relays with `v2/relaycfg.js`:
relay/provider select → base URL → the relay's models (`/api/models`, on change,
cached per URL/key/protocol) → claimed model from the knowledge base
(`/api/kb/resolve` preselects it) → derived declared provider, plus **Save to
knowledge base** (`POST /api/kb/relays`). Its pure helpers are tested under node.
The custom suite's **Dimensions to run** chips are `v2/dimpick.js`. The
**Jobs** page (`v2/jobs.html`, `/jobs`, #327) lists every background audit
and monitor run (`GET /api/jobs`) with `v2/jobs.js` and `v2/jobs.css`; it
replaced the "Running" tabs of the Audit and Monitors pages. One list (`kind:
"all"`: each row has an Audit or Monitor badge) holds the running runs, then
the queued ones, each in the order they started or were queued; a queued
row names the run it waits for (`blocked_by`) and links to that row
(`<li id="job-<id>" tabindex="-1">`, which takes the focus). Failed runs,
which never reach History, are a second list ("Failed recently",
`opts.failed`) with **Dismiss** (dismissed ids are kept in `localStorage`;
the focus moves to the next Dismiss, else to the list's heading). Each list
has its heading with a count and an EmptyState. Nothing is polled on a timer
(`live: true`: `/api/jobs` is read at start and on every `ekte:live`, and
each running run is followed through `/api/jobs/<id>/events`, #161). The
header's **Jobs** link carries the number of runs that are running right
now (`nav.js`, a `.tab-count.live`, hidden at 0): the header reads
`/api/jobs` at load and on `ekte:live`, takes any fresher answer a page
passes on as an `ekte:jobs` event (the Jobs and Monitors pages do), and
dispatches `ekte:jobs` itself; the Audit page's notice counts its queued and
running audits from it. The
Knowledge page draws each of its three tabs with one section component,
`v2/kbsection.js`, on top of the DOM-free helpers in `v2/kbview.js`.

The v2 **Analytics** page (`v2/analytics.html`, #126) only draws: every
number, grade, colour family, delta direction (`direction`, `trend_key`) and
request outcome class comes from `/api/analytics/*`, `/api/filters/options`
and `/api/metrics` (`docs/dev/web-server.md`, "Analytics API"); labels are the
registry's i18n keys (`EkteFilters.keyed`), values are formatted by the
metric's `format`. It has one `<section class="card panel">` per panel under
the shared filter panel (`EkteFilters`: range, surface, relay, model, suite,
protocol, probe requests, execution and the page-wide **Group by** `group`),
so new panels slot in. The **KPI grid** is the summary's 12 `tiles` in
`KPI_GRID` order, 4 columns × 3 rows at desktop width (2 columns on phones). The
Errors, Relay overhead, Model integrity and Billing panels open with their
own headline tiles (the summary's `kpi.set` of the same name, with changes
against the previous range). The **errors** panel stacks the relay's outcome
classes over the calls it answered (429, relay timeout, 5xx, 4xx and other)
and keeps network and ekte failures apart, greyed out in legend and tables
(they are not the relay's fault); its tiles show the relay's rates and then the
impaired share, tagged "All calls".

**KPI tiles** (#208). Every key figure of the UI is one component,
`v2/kpi.js` (`window.EkteKpi`) with `v2/kpi.css`: the Analytics tiles, the
live performance panel and a report's performance tiles (`perf.js`), the
History group trends and a report's verdict scores. A tile is
`{ id, label, text, unit, value, na, hint, delta, note, caption, group, tag,
family, slot, sr }`; `EkteKpi.fromServer(tile, ctx)` maps a server tile
(`metrics.tile()`, labelled by `Metric.tile_label_key`: the KPI label, else
the short one) onto it. `html(tiles, opts)` draws a list: the `grid`
variant (#233: boxes in as many columns as fit, each at least `--kpi-min`
150 px wide; no page sets a column count. Each tile is a subgrid of four
rows, label, value, change and caption, shared by the tiles of its row, so
the values of a row sit on one baseline; a label takes at most two lines) or
`compact` (label over value, a `slot` such as a sparkline beside them, sized by
`--kpi-slot-w` / `--kpi-vw`). A tile with `na` keeps its slot and shows "n/a"
("Not measured on this surface"); the delta's colour and word follow
`direction` (`none`: faded, described by the "previous period has fewer than
N runs" note; better is the success colour, worse the danger colour); a new
`group` starts with a tile whose `tag` (`metric.<id>.tag`, e.g. "All calls")
names its other base, never with a border style of its own; the shown figure is
`aria-hidden` beside a screen-reader value (`sr` overrides it). `count()`
counts figures up from the ones shown before (per box or `key`; never under
reduced motion or on a quiet redraw); `mount()` returns `update(tiles)`,
which patches the same tiles in place (the live panel: focus is never moved).
A `hint` is a toggletip (hover and focus, hoverable, Escape hides it), wired
once for the whole document. Its charts come from
`v2/charts.js` (`EkteCharts.timeChart`: hand-drawn inline SVG with median line,
p25–p75 band, gaps for empty buckets, faded markers for `low_n` buckets,
annotation lines and a hover tooltip; `fmt` / `fmtDelta` format values by unit)
and `v2/charts.css` (four validated series colors per theme, told apart by
marker shape too). Every chart is also rendered as a data table.

Every Analytics table is the shared Table (`EkteTable`, below): the page's
`dataTable(spec)` gives it the state of `EkteFilters` (page-only URL keys
`<id>.sort` and `<id>.cols`, written quietly) and the panel's `.sortst`
status, and `discHTML` wraps it in the **Show as table** disclosure.

Each panel is self-contained: a `PANELS` registry in the page script lists its
section id, `load()` (fetch with the current filters and view, then render) and
`render()` (redraw from the loaded data, e.g. on a language switch), so panels
can be rearranged without touching each other. `EkteCharts.heatmap` draws the
weekday × hour grid (five-step one-hue sequential scale per theme, hatched cells
for `low_n`, outlined empty cells), `EkteCharts.stackBars` the stacked error
bars, and `timeChart` takes a `ref` line (100% billing ratio).
`EkteCharts.donut` (a ring of parts of one whole with an HTML figure in the
middle) and `EkteCharts.meter` (a thin bar of parts) draw the Coverage card of
the accessibility report; their `k-*` colors (who decides a step: blue the
test suite, violet a person) come from `tokens.css`. `v2/chartmotion.js`
(`EkteMotion.enter`, styles in `v2/chartmotion.css`) draws a donut clockwise and grows meters from the left,
like every other chart, only when new data arrives and never under reduced
motion or the header's "Motion off".

The **performance timeline** (`perf.js` `chartSvg`) is one chart for the live
panel of a running audit and for the report view; the downloaded HTML and PDF
reports draw the same plot from `ekte/report/performance.py` `Timeline` (inline
SVG there, ReportLab in `ekte/report/pdf.py`), including each endpoint's running
median and p25–p75 band (`ekte/perf/trend.py`). Its time axis ends where the
last request ended (`timeAxis` / `time_axis`: no rounded-up end; ticks only
where their label fits). It sweeps in like the other line charts (the band
grows out of its line). While an audit runs, the live panel's time axis creeps
on with the clock between requests (`Live.creep`: one animation frame at a
time, positions only, never the accessible name); when an axis changes, the
requests slide to their new place and the line and band morph
(`EkteMotion.rescale`). With reduced motion or "Motion off" none of it runs:
the axis ends at the last request and changes only when one lands.
`Live.stop()` (the audit's end) brings it back to the last request.

The page header and the filter panel sit above five in-page tabs
(`v2/tabs.js`, as on Knowledge): each `PANELS` entry names its `tab` (and
sub-tab) and the URL namespaces it reads, and only the shown panels load, each
with its own `AbortController` and all at once through
`EkteFilters.fetchWidget`; a filter change reloads them and marks the others
stale (`activate()` loads them when shown), a widget key (`trend.*`, `heat.*`,
`board.*`, `errors.*`, `bill.*`) reloads its panel only. The whole view is the
URL query string (`EkteFilters`): shared filters, widget keys sent to their
endpoint, page-only keys no endpoint reads (`bill.metric`, `lb.sort`,
`table.*` for open data tables, `*.cols` for the extra columns of a wide
table: `dataTable({base, colsKey})` shows `base` and offers the rest in the
table's **Columns** multi-select) and the view keys `tab`, `os` / `ts` / `rs`
(sub-tabs); **Copy link to this view** in the panel's foot copies it. Old
`#tab=…` fragment links open the defaults. The collapsible filter
panel is `v2/filterpanel.js` + `v2/filterpanel.css`, shared with History, Monitors and Knowledge:
`EkteFilterPanel.create(section, {label, title, storeKey, open, onReset})`
returns `render({body, foot, count, summary})`, `sync({count, summary})`,
`setOpen()` and `focusStart()`; the page owns its filters and fields, the panel
the toggle with its active-filter badge, the one-line summary shown while
closed, the remembered open state and **Reset filters**.

The v2 **History** page (`v2/history.html`, #127) only draws: groups, their
trend tiles and rows come from `GET /api/history/groups` and
`GET /api/history/runs` (`docs/dev/web-server.md`, "History API"), with the
server's order, grades, colour families (`family`) and trend text keys
(`trend_key`); the page keeps layout, sparkline scaling (0–100 for scores, the
grade scale, else the points' range), number and date formatting and the
collapsed groups (localStorage). The first page of groups (20) loads with the
first page of rows of every open group; "Show more" under a group appends its
next page by cursor (`runs.after`), "Show more groups" the next groups
(`groups.after`); focus stays on the button while more remain, then moves to
the first added row or group toggle, and `#hmore` announces the count. The URL
holds the filters (`EkteFilters`), the sort (`groups.sort`, also sent as
`runs.sort`), the trends (`trend.metrics`, default `score,latency_p50`) and the
focused run (`runs.focus`: the open report or the last row "Show more"
revealed; a `#r-<id>` link sets it), sent as `groups.focus` / `runs.focus` so
a copied link shows that run again, also outside the filters: when only the range leaves it
out (`focus.by_range_only`), the range widens to a custom range from the run's
day and the page notice says so once; otherwise the notice offers "Show it",
which clears the filters in `focus.excluded_by` and moves focus to the run
(see `docs/dev/web-server.md`, **The `focus` answer**). A **run row** (#232)
is two lines of one height: time, verdict badge, score and grade, then one
muted sans details line (`metaHTML`: mode · Monitor · suite · surface ·
protocol · stream mode · p50; on phones it wraps, and its " · " separators are
drawn by CSS so no line starts or ends with one). The row's actions (re-run,
schedule, delete; a monitor's run links to its monitor instead) are centred on
the first line and always show (quiet, muted icons). On phones the group's trends follow its title in one row. The trend picker (in the filter panel,
`EkteFilters` `extra`) lists `history_trends` of `GET /api/metrics` by
`label_key`; `v2/trendpick.js` (`EkteTrendPick.clean / toggle / buttons`,
tested under node) keeps one or two on: with two on the others are `disabled`
and `aria-disabled`, with one on that one is, and a "2 / 2" hint next to the
label (the group's description, in words for screen readers) counts them.

**Shared filters and URL state** (`v2/filters.js`, `window.EkteFilters`, #125;
History (#127), Analytics (#126) and Monitors (#160) use it, Knowledge keeps
its own fields). One module owns the filter fields, the view state and widget
fetching, inside the `filterpanel.js` frame; it holds no metric logic.
`EkteFilters.create({section, fields, defaults, page, onChange, optionsUrl, foot, extra, live})`
(`foot`: HTML or a function returning it, `extra()`: the page's own controls
after the fields, both called on every render):
`fields` are keys of the Query core URL schema (`docs/dev/web-server.md`) the
page shows (`range` brings `from` / `to`); their types, labels, fixed values,
"(unknown)" (`-`) and the option lists of `GET /api/filters/options` (read as
`{"<key>": [{value, label?, runs?}]}`, asked with the shared filters) live in
the module.

- **The query string is the view.** It is read on load and every change is
  written with `history.replaceState` (no history entry, no reload). Shared
  filters are top-level keys, widget keys are namespaced with a dot
  (`trend.metric`, `runs.after`), view keys (`tab`) are never sent to an
  endpoint. Values equal to their default are left out (`key=` keeps an empty
  value over a non-empty default); unknown keys, invalid values and keys of
  fields the page does not show are dropped, so old links (`#hash`, `days`,
  `min`, `stream_mode`, `exec=adhoc`) open the defaults.
- `state()` is the parsed view; `widgetParams(ns)` the query string a widget
  sends, unchanged: the shared filters with a value plus its `ns.*` keys
  (`EkteFilters.state()` / `.widgetParams()` ask the page's instance).
- **localStorage is only a fallback** (#154): the remembered filters apply when
  the URL has no filter key of the page (the URL always wins), and are then
  written into the URL; every access is wrapped in try/catch. Two memories:
  `ekte.v2.filters.shared` (JSON `{key: value}` of the shared keys, values at
  the page's default left out) and `ekte.v2.filters.<page>` (the page's own
  last filters, a query string, written in both modes). The per-viewer
  preference `ekte.v2.filters.scope` is `"shared"` (default) or `"page"`,
  set by **Keep filters across pages**, a checkbox in the panel's foot on
  every page with `page` (never part of the URL).
  - Shared: a page takes the keys it shows from the shared memory, and the
    keys flagged `page: true` in `FIELDS` (`q`: search text belongs to one
    list) from its own. A change merges only the keys the page shows into the
    shared memory, so a page without `range` never erases another's. With no
    shared memory yet, the page's own memory applies.
  - Per page: everything comes from the page's own memory.
  - Turning the checkbox on leaves the view as it is and writes its shared
    keys into the shared memory; turning it off copies nothing.
  - Pure helpers, tested under node with an injected `storage`:
    `initial(search, {fields, defaults, page, storage})`,
    `remember(page, state, fields, defaults, storage)`, `scope(storage)`,
    `setScope(value, storage, {state, fields, defaults})`.
- `load({ns: {url, done, fail}})` fetches every widget at once through
  `EkteFilters.fetchWidget(url, {signal})`: a plain `fetch` (default cache
  mode, `credentials: "same-origin"`, `Accept: application/json`) that keeps
  no copy of its own. The server's `ETag` + `Cache-Control: no-cache` make the
  browser's HTTP cache hold every answer, across reloads and pages, and
  revalidate it on each use; a `304` reaches the page as a `200` with the
  stored body. An error status rejects with an `Error` carrying `.status` and
  the server's message. History's status and report detail
  (`/api/history/status`, `/api/history/{id}?trend=1`) load through it too. A
  newer load or any filter change aborts the requests in flight
  (`AbortController`); `fail` gets one widget's error, never an abort.
- **Copy link to this view** sits in the panel's foot on every page using the
  module (a selected read-only field where the clipboard refuses).
- **Relay / model** (`kind: "multi"`, several values, #205) are the shared
  multi-select (`v2/multiselect.js`, `EkteMulti`, issue 324; styles
  `.ekf-ms*` in `ekte.css`), which a table's **Columns** choice uses too: a button
  styled like the selects (`.ekf-ms-btn`, `aria-haspopup`, `aria-expanded`,
  named by the field label plus its value: "All", the one value, or "N
  relays" with a count badge). It opens `.ekf-ms-pop`, a `role="group"` named
  by the label, holding native checkboxes (`data-m`) with run counts,
  **Select all** / **Clear** and, from six values on, a search box
  (**Select shown** then adds only the matches). Ticking every value keeps the
  full list in the URL; only an empty list is All. ArrowDown on the button
  (or Enter / Space) opens it and moves focus in; arrows move, Escape closes
  and returns to the button; a click or focus outside closes it. The open list
  survives `render()` (new option counts), focus coming back by `data-fk`.
- **Accessibility**: every field has a visible label, the frame keeps focus,
  badge, summary and Reset, and each change is announced in the page's `#live`
  region ("Filters updated: N active"; a search in a relay / model list: "N of
  M shown").
- `EkteFilters.keyed(key, labels)` reads an i18n key such as `metric.score`,
  falling back to `GET /api/metrics`' `labels` (English has no keyed strings).

**Live refresh** (`v2/live.js`, `window.EkteLive`, #156; History,
Analytics, Monitors and the Audit page load it). One poller per tab (a second copy of the script changes
nothing) asks `GET /api/version` every 10 s while
`document.visibilityState` is `visible`, and once as soon as the tab is shown
again; a hidden tab sends nothing. It is a plain `fetch`, so the browser
revalidates by `ETag` and an unchanged answer is a `304`. When a token
changes it dispatches `ekte:data` (a history write from any process, the CLI
included) and / or `ekte:live` (a job or monitor run started or ended,
monitor settings changed) on `window`, with `detail: {before, after}`; the
first answer is only the baseline. Errors are silent and the next tick asks
again. `EkteLive.start()` / `stop()` / `poll()` / `tokens()` are for tests;
`EkteLive.version()` asks once without touching the baseline. The scheduling
logic is `EkteLive.createPoller(env)`, pure (clock, request, visibility and
events passed in) and tested under node (`tests/test_web_v2_live_js.py`). No
page polls a data endpoint on a fixed interval: they refetch their own cached
URLs only on an event.

- **Analytics**, on `ekte:data`: the panels already loaded load again with the
  same view, in place and quietly. The shown ones load now, the others are
  marked stale and load when their tab is shown. `p.quiet` makes `panelLoad`
  keep the panel until the answers are in and redraw it through
  `stillRender()`: `state.still` (no count-up, no chart entry motion),
  `steady()` (the scroll position) and the panel's focused control focused
  again (by id, control attribute or place). Open tables and sub-tabs are URL
  keys, so they stay. Nothing is announced: `#live` is left alone and the page
  notice is repainted with `aria-live="off"` until the next change the viewer
  makes. The filter options update too, but not the panel while it has the
  focus. A failed quiet load keeps what is shown. A filter change aborts it
  (each panel's `AbortController`); during a filter change's own load the
  refresh waits for it. An empty page ("no audits yet") starts quietly with its
  first saved run.
- **History**, on `ekte:data`: the list never reloads by itself. The page asks
  the groups' answer for the current filters with `groups.limit=1` and no
  `trend.*` key (a cached URL; the server computes no trend, #194) and reads
  `total_runs`; N is that total minus the total shown. A notice above the list
  (`#fresh`, drawn by `notice.js` with `role: false`: no live region itself)
  says "N new runs" with **Show** (N > 0) or "History changed" with
  **Refresh**. It is announced once, politely, through `#live`; a further
  change while it is shown updates N in place without a new announcement. The
  button loads the list again (the focused run and collapsed groups kept) and
  moves focus to the focused run, else the first one. Any load of the list (a
  filter or sort change too) removes the notice. Each load notes the data
  version it shows (`EkteLive.version()`, asked before the list), so a change
  the page made itself (a delete) raises no notice.

**No business logic in pages.** History and Analytics (and every page that
shows metrics) draw what the server sends; they compute no metric, grade,
colour family, delta direction, outcome class, filter, grouping or order of
their own. The server sends values with their `grade`, `family`,
`direction`, `trend_key`, units (`format`) and label keys
(`docs/dev/web-server.md`, "Metric registry"); the page keeps only layout,
sparkline and chart scaling, number and date formatting per language,
animation and remembering the current view. A new rule (a threshold, a
classification, a new aggregate) goes into `ekte/web/metrics.py`,
`ekte/scoring.py` or `ekte/web/query.py`, never into a page;
`tests/test_metrics_e2e.py` fails when a page compares a score with a grade
threshold, an HTTP status with a code, or defines its own median.

**Pages and links between them** (#159). `EkteFilters.PAGES` lists the
filter keys each page shows (`history`, `analytics`, `watches`: #150, design
D); History and Analytics create their panels with `fields: PAGES[page]` and
keep no list of their own. `EkteFilters.href(page, state, extra)` (pure,
tested under node) builds `"/<path>?<query>"` for another page with
`URLSearchParams`: only the target's keys (plus `from` / `to` with a custom
range), so a key the target does not show (History's `risk` on Analytics)
never travels silently; the source's widget and view keys and `tz` are
dropped. `range` is written whenever the source has one, `range=` for all
time too, so the target's default range never applies by accident. `extra`
replaces filter keys (a group's `relay`) and appends widget and view keys
(`{tab: "overview"}`, `{"runs.focus": 42}`). Every History group header has
an **Open in Analytics** link: the group's relay and model as the server
keys them (the two parts of the `relay_model` group key, `(unknown)`
included: the values the `relay` / `model` filters match), the current
History filters Analytics shows and
`tab=overview`; its accessible name ("Open in Analytics: model · relay")
names the group, so the links on one page are unique.

**Monitors** (`v2/watches.html`, #160) is the third page of the pattern. Its
panel is `EkteFilters.create({page: "watches", fields: PAGES.watches,
optionsUrl: "/api/watches/options"})`: the monitor keys `q`, `surface`,
`relay`, `model`, `suite`, `api`, `stream` plus its own `state`
(`active` / `paused` / `draft`) and `alerting` (`yes` / `no`), flagged
`page: true` in `FIELDS` so they are remembered per page and never shared;
the options count monitors (`monitors` in place of `runs`). The filters are
the URL query string; `#w-<id>` links still open a monitor, and clear the
filters for that view (not in the remembered filters) when they hide it.
The list is one cached URL, `EkteFilters.fetchWidget("/api/watches?" +
widgetParams())`, fetched on load, on every filter change, after a change
made on the page and on `ekte:live` (`v2/live.js`); cards show the server's
`state` and `alerting`. "No monitors match these filters" (with **Clear
filters**) and "No monitors yet" are two empty states. Live state is not in
the list: on the same occasions the page reads `GET /api/jobs` and opens an
`EventSource` on `/api/jobs/monitor-<id>/events` for every queued or running
monitor; `EkteJobs.progress()` (`v2/jobs.js`, tested under node) counts the
progress from its events as the server does for `/api/jobs`, and the card's
bar is updated in place. The stream is closed when the run ends (`done`:
the page asks `EkteLive.poll()`, whose `ekte:live` reloads the list) or
fails (the next `ekte:live` reads `/api/jobs` again). The page passes each
`/api/jobs` answer on as an `ekte:jobs` event (the header's count); its runs
are listed on the Jobs page. Nothing on the page is polled on a timer.

Links from a monitor card, all `EkteFilters.href`, named "<link>: <monitor
name>": **Open in Analytics** (`watch=<id>`, `surface`, `relay` = its
`relay_key`, `model` = claimed model else model, `suite`, `stream`, `api`,
`exec=monitor`, `tab=overview`), **Open in History** (the last run:
`watch=<id>`, `surface`, `relay`, `model`, `suite`, `runs.focus=<report>`)
and **From run #n** (the same without `watch`, since the run the monitor
was made from is not one of its runs). History widens its range to a focused
run outside it (#157), so both find the run whatever its age. Links to
Monitors: every History group header has **Monitors for this relay and
model** beside **Open in Analytics** ("Monitors for this relay and model:
model · relay"), and the Analytics panel's foot has **Monitors for these
filters** once a relay or model is chosen.

**Translation convention.** The pages are written in English
(`<html lang="en">`); every translatable element carries the same English
again in `data-en` (and `data-en-placeholder`, `data-en-title`,
`data-en-aria-label`). That English is the lookup key for every other
language, Chinese included: `lang.js` replaces the markup with the chosen
language's string from `ekte/i18n/locales/`, and a missing one stays English.
The server puts the language of the `ekte_lang` cookie into `<html lang>` and
the `<title>` (`ekte/web/caching.py`), so the browser tab never shows another
language while the page loads. Scripts use
`T(zh, en)` for dynamic text and `EKTE_LANG.server(text)` for text coming from
the backend (detector names, recommendations, verdict sentences).
