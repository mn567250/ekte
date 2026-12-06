"""Every table of web UI v2 is the shared Table (issue 320, datatable.js and
ekte.css): a <table class="tbl"> with a caption, inside a scroll box that is
a focusable region named by that caption, so a keyboard can scroll a wide
table and a screen reader lists it by name; number cells are right-aligned
(.n). Every table is framed and spaced from the spacing scale (issue 331).
Checked on every page with its disclosures open, on the audit page's
live performance panel and on a History report (performance tables and a
check's attributes), where the report's data table also sorts and the live
one does not.
"""

from __future__ import annotations

from typing import Any

import pytest

from tests.a11y.harness import PAGES, assert_no_issues, expand_all, settle, show_tab, tab_states
from tests.a11y.test_time_media import open_state

TABLES_JS = """() => {
  const out = [];
  const vis = (el) => !!el.getClientRects().length;
  for (const t of document.querySelectorAll('table')) {
    if (!vis(t) && !t.closest('[hidden]')) continue;
    const where = (t.querySelector('caption') || {}).textContent || t.className;
    if (!t.classList.contains('tbl')) out.push(`${where}: not .tbl`);
    const cap = t.querySelector(':scope > caption');
    if (!cap || !cap.textContent.trim() || !cap.id) { out.push(`${where}: no caption with an id`); continue; }
    const box = t.closest('[role=region]');
    if (!box || !box.classList.contains('tscroll')) { out.push(`${where}: not in a .tscroll region`); continue; }
    if (box.getAttribute('tabindex') !== '0') out.push(`${where}: its scroll box is not focusable`);
    if (!(box.getAttribute('aria-labelledby') || '').split(/\\s+/).includes(cap.id))
      out.push(`${where}: its scroll box is not named by the caption`);
    if (t.querySelector('td.r, th.r')) out.push(`${where}: a number cell is .r, not .n`);
  }
  return out;
}"""

# The spacing in and around every table (issue 331), from the spacing scale
# (--s-2 8 px, --s-3 12 px, --s-4 16 px): a 1 px frame; cells 12 px top and
# bottom, 8 px left and right, a visible caption's top 12 px and side 8 px; 16 px from the content before the table block (its
# filters, Columns row or frame) and to the content after it; 12 px between
# the block's parts and between a toggle and the table it shows. Also (issue
# 388): the table is as wide as its frame, its column labels break only
# between words, and a pinned column has the background of the box around it.
SPACING_JS = """() => {
  const out = [];
  const px = (v) => Math.round(parseFloat(v));
  const shown = (e) => {
    if (!e.getClientRects().length || e.classList.contains('sr-only')) return false;
    const p = getComputedStyle(e).position;
    return p !== 'absolute' && p !== 'fixed';
  };
  const box = (e) => e.getBoundingClientRect();
  // the element before / after `el` in the flow, climbing while `el` is the first / last one
  const near = (el, dir) => {
    for (let e = el; e && !e.matches('body, [role=tabpanel], .panel, .card, .disclosure-body, .tbody'); e = e.parentElement) {
      let s = e[dir];
      while (s && !shown(s)) s = s[dir];
      if (s) return s;
    }
    return null;
  };
  const toggle = (e) => e.matches('.disclosure, .linkbtn');
  for (const sc of document.querySelectorAll('.tscroll')) {
    if (!shown(sc)) continue;
    const t = sc.querySelector('table');
    if (!t) continue;
    const name = (t.querySelector('caption') || {}).textContent || t.className;
    const cs = getComputedStyle(sc);
    if (cs.borderTopWidth !== '1px' || cs.borderLeftWidth !== '1px') out.push(`${name}: no 1px frame`);
    const cell = t.querySelector('tbody td');
    if (cell) {
      const c = getComputedStyle(cell);
      const pad = [c.paddingTop, c.paddingRight, c.paddingBottom, c.paddingLeft].map(px);
      if (pad.join('/') !== '12/8/12/8') out.push(`${name}: cell padding ${pad.join('/')}, not 12/8/12/8`);
    }
    // issue 388: the table fills its frame; a column label breaks only
    // between words; a pinned cell paints the background of the box around
    // the table, not a lighter strip
    if (t.offsetWidth < sc.clientWidth - 1) out.push(`${name}: ${t.offsetWidth}px wide in its ${sc.clientWidth}px frame`);
    for (const th of t.querySelectorAll('thead th')) {
      const c = getComputedStyle(th);
      if (c.overflowWrap !== 'normal' || c.wordBreak !== 'normal')
        out.push(`${name}: a column label may break inside a word (${c.overflowWrap}, ${c.wordBreak})`);
    }
    let bg = 'rgba(0, 0, 0, 0)';
    for (let e = sc.parentElement; e; e = e.parentElement) {
      const b = getComputedStyle(e).backgroundColor;
      if (b !== 'rgba(0, 0, 0, 0)' && b !== 'transparent') { bg = b; break; }
    }
    const pin = [...t.querySelectorAll('th, td')].find((c) => getComputedStyle(c).position === 'sticky' && getComputedStyle(c).left !== 'auto');
    if (pin && getComputedStyle(pin).backgroundColor !== bg)
      out.push(`${name}: its pinned column is ${getComputedStyle(pin).backgroundColor}, the box around it ${bg}`);
    const cap = t.querySelector(':scope > caption');
    if (cap && shown(cap)) {
      const c = getComputedStyle(cap);
      if (px(c.paddingTop) !== 12 || px(c.paddingLeft) !== 8) out.push(`${name}: caption padding ${c.padding}`);
    }
    const dtw = sc.closest('.dtw');
    const block = dtw && !sc.closest('.dtw .tscroll .dtw') && dtw.contains(sc) && !dtw.closest('.tscroll') ? dtw : sc;
    const parts = block === dtw ? [...dtw.children].filter(shown) : [sc];
    for (let i = 1; i < parts.length; i++) {
      const g = Math.round(box(parts[i]).top - box(parts[i - 1]).bottom);
      if (g !== 12) out.push(`${name}: ${g}px between ${parts[i - 1].className} and ${parts[i].className}, not 12`);
    }
    const prev = near(block, 'previousElementSibling');
    if (prev) {
      const g = Math.round(box(parts[0]).top - box(prev).bottom), want = toggle(prev) ? 12 : 16;
      if (g !== want) out.push(`${name}: ${g}px after ${prev.tagName.toLowerCase()}.${prev.className}, not ${want}`);
    }
    const next = near(block, 'nextElementSibling');
    if (next) {
      const g = Math.round(box(next).top - box(parts[parts.length - 1]).bottom);
      if (g !== 16) out.push(`${name}: ${g}px before ${next.tagName.toLowerCase()}.${next.className}, not 16`);
    }
  }
  return out;
}"""


@pytest.mark.bitv("9.1.3.1", "9.2.1.1", "9.4.1.2")
@pytest.mark.parametrize("page_id", list(PAGES))
def test_every_table_is_the_table_component(open_page, page_id: str) -> None:
    page = open_page(PAGES[page_id])
    expand_all(page)
    assert_no_issues(page.evaluate(TABLES_JS), f"{page_id} [en]", "table-component")


@pytest.mark.parametrize("page_id", list(PAGES))
def test_table_spacing(open_page, page_id: str) -> None:
    """Every table in every tab (issue 331): frame, padding and the gaps
    around it, see SPACING_JS."""
    page = open_page(PAGES[page_id])
    issues: list[str] = []
    for state in tab_states(page) or [""]:
        if state:
            show_tab(page, state)
            settle(page)
        expand_all(page)
        issues += [f"{state or 'page'}: {i}" for i in page.evaluate(SPACING_JS)]
    assert_no_issues(issues, f"{page_id} [en]", "table-spacing")


def _open_data_table(page: Any) -> Any:
    tog = page.locator(".zp-data > .disclosure").first
    if tog.get_attribute("aria-expanded") != "true":
        tog.click()
        settle(page)
    return page.locator(".zp-data-scroll").first


@pytest.mark.bitv("9.1.3.1", "9.2.1.1", "9.4.1.2")
def test_live_performance_table_is_the_base_layer_without_sorting(open_page) -> None:
    """While an audit runs, its data table grows: base layer, no sort buttons."""
    page = open_state(open_page, "audit-running")
    box = _open_data_table(page)
    issues = list(page.evaluate(TABLES_JS))
    if not box.locator("table").count():
        issues.append("the live data table did not open")
    if box.locator("[data-sort]").count():
        issues.append("the live data table has sort buttons")
    issues += page.evaluate(SPACING_JS)
    assert_no_issues(issues, "audit-running [en]", "live-table")


@pytest.mark.bitv("9.1.3.1", "9.2.1.1", "9.4.1.2", "9.4.1.3")
def test_report_performance_tables_and_sorting(open_page) -> None:
    """A History report: every table is the base layer; the performance data
    table sorts by its columns (largest first for numbers), keeps the sort in
    the URL (perf.sort) and announces it."""
    page = open_state(open_page, "history-charts")
    issues = list(page.evaluate(TABLES_JS))
    if not page.locator(".zp-data-scroll table").count():
        issues.append("the report has no performance data table")
    box = _open_data_table(page)
    btn = box.locator('[data-sort$=":value"]')
    if not btn.count():
        issues.append("the report's data table has no sort button for its value")
    else:
        btn.click()
        settle(page)
        th = box.locator('th[aria-sort="descending"]')
        if not th.count():
            issues.append("the value column is not marked sorted descending")
        if "perf.sort=value.desc" not in page.url:
            issues.append(f"perf.sort is not in the URL: {page.url}")
        st = box.locator("[role=status]")
        if not st.count() or not (st.first.text_content() or "").startswith("Sorted by "):
            issues.append("the sort is not announced")
        if (
            page.evaluate(
                "document.activeElement && document.activeElement.dataset.sort || ''"
            ).endswith(":value")
            is False
        ):
            issues.append("the focus left the sort button")
    issues += page.evaluate(TABLES_JS) + page.evaluate(SPACING_JS)
    # a check's "Show all" attributes table, when the seeded report has one:
    # the same frame, under its toggle
    more = page.locator(".linkbtn.more[aria-controls]").first
    if more.count():
        more.click()
        settle(page)
        issues += page.evaluate(TABLES_JS) + page.evaluate(SPACING_JS)
    assert_no_issues(issues, "history report [en]", "report-tables")
