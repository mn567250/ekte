"""The Accessibility page's test steps table is the shared Table (#320,
datatable.js): every column sorts (step numbers part by part, results worst
first), the filters above it and the sort live in the URL (steps.*), a
change redraws only the table with no request, and a step's test names sit
behind a nested closed disclosure, one per line, wrapping only between
words (#319).
"""

from __future__ import annotations

from typing import Any
from urllib.parse import parse_qs, urlparse

import pytest
from playwright.sync_api import Page

from tests.a11y.harness import assert_no_issues, settle

ROWS_JS = """() => Array.from(document.querySelectorAll('#steps tbody tr')).map((tr) => ({
  step: tr.cells[0].textContent.trim(), level: tr.cells[2] && tr.cells[2].textContent.trim(),
  status: tr.cells[4] && tr.cells[4].textContent.trim() }))"""
SORTED_JS = """() => Array.from(document.querySelectorAll('#steps th[aria-sort]'))
  .map((th) => [th.querySelector('[data-sort]').dataset.sort, th.getAttribute('aria-sort')])"""
# per test-name <code>: does any line break fall inside a word (not after "_")?
BREAKS_JS = """(id) => {
  const out = [];
  let wrapped = 0;
  for (const code of document.querySelectorAll('#' + CSS.escape(id) + ' code')) {
    const text = code.textContent, range = document.createRange();
    let lastTop = null;
    // walk the text nodes (one per part up to a "_") character by character
    const walker = document.createTreeWalker(code, NodeFilter.SHOW_TEXT);
    let prev = "";
    for (let n = walker.nextNode(); n; n = walker.nextNode()) {
      for (let i = 0; i < n.length; i++) {
        range.setStart(n, i); range.setEnd(n, i + 1);
        const top = Math.round(range.getBoundingClientRect().top);
        if (lastTop !== null && top > lastTop + 2) { wrapped++; if (prev !== "_") out.push(text); }
        lastTop = top; prev = n.data[i];
      }
    }
  }
  return { broken: out, wrapped: wrapped };
}"""


def _open(
    open_page: Any, query: str = "", viewport: dict[str, int] | None = None
) -> tuple[Page, list[str]]:
    page = open_page("/accessibility" + query, viewport=viewport)
    calls: list[str] = []
    page.on("request", lambda r: calls.append(r.url))
    settle(page)
    page.wait_for_selector("#steps tbody tr")
    return page, calls


def _query(page: Page) -> dict[str, list[str]]:
    return parse_qs(urlparse(page.url).query, keep_blank_values=True)


def _steps(page: Page) -> list[dict[str, Any]]:
    return list(page.evaluate(ROWS_JS))


def _num(step: str) -> list[int]:
    return [int(x) for x in step.split(".")]


@pytest.mark.bitv("9.1.3.1", "9.1.3.2", "9.4.1.2", "9.4.1.3")
def test_steps_sort_by_every_column(open_page) -> None:
    """Each header is a sort button (aria-sort, focus kept, announced, in the
    URL, no request); Step sorts numerically part by part, Status worst
    first; the third click restores the report's order; a link opens sorted."""
    page, calls = _open(open_page)
    issues: list[str] = []
    own = [r["step"] for r in _steps(page)]
    heads = page.locator("#steps thead th")
    if heads.count() != 5 or page.locator("#steps thead th [data-sort]").count() != 5:
        issues.append(f"not every column has a sort button: {heads.all_inner_texts()}")
    calls.clear()
    step = page.locator('[data-sort="steps:step"]')
    for dir_, aria in (("asc", "ascending"), ("desc", "descending"), (None, None)):
        step.click()
        settle(page)
        what = f"Step after the click to {dir_ or 'its own order'}"
        got = page.evaluate(SORTED_JS)
        if got != ([["steps:step", aria]] if aria else []):
            issues.append(f"{what}: aria-sort is {got}")
        if (
            page.evaluate("document.activeElement && document.activeElement.dataset.sort")
            != "steps:step"
        ):
            issues.append(f"{what}: the focus left the sort button")
        if _query(page).get("steps.sort") != ([f"step.{dir_}"] if dir_ else None):
            issues.append(f"{what}: the URL holds {_query(page).get('steps.sort')}")
        said = page.locator("#steps-st").inner_text().strip()
        rows = [r["step"] for r in _steps(page)]
        if dir_:
            want = sorted(own, key=_num, reverse=dir_ == "desc")
            if rows != want:
                issues.append(f"{what}: order {rows[:6]}…")
            if not said.startswith("Sorted by Step"):
                issues.append(f"{what}: announced {said!r}")
        elif rows != own:
            issues.append(f"{what}: not back in the report's order")
    page.locator('[data-sort="steps:status"]').click()
    settle(page)
    rank = {"Fail": 0, "Manual review pending": 1, "Not tested": 2, "Pass": 3, "Not applicable": 4}
    statuses = [rank.get(r["status"], 9) for r in _steps(page)]
    if statuses != sorted(statuses):
        issues.append(f"Status does not sort worst first: {statuses}")
    if [c for c in calls if "/api/" in c or c.endswith(".json")]:
        issues.append(f"sorting fetched {calls}")
    page.close()
    page, _ = _open(open_page, "?steps.sort=step.desc")
    if page.evaluate(SORTED_JS) != [["steps:step", "descending"]]:
        issues.append("a link with steps.sort=step.desc does not open the table sorted")
    assert_no_issues(issues, "accessibility [en]", "steps-sort")


@pytest.mark.bitv("9.1.3.1", "9.4.1.2", "9.4.1.3")
def test_steps_filters_go_to_the_url(open_page) -> None:
    """The filters above the table narrow the rows, say how many show (a
    status), keep their field focused and go to the URL; a link restores
    them; sort and filters combine."""
    page, _ = _open(open_page)
    issues: list[str] = []
    total = len(_steps(page))
    page.select_option("#f-level", "AA")
    settle(page)
    rows = _steps(page)
    if not rows or any(r["level"] != "AA" for r in rows) or len(rows) >= total:
        issues.append(f"level AA leaves {[r['level'] for r in rows]}")
    if _query(page).get("steps.level") != ["AA"]:
        issues.append(f"the URL holds {_query(page).get('steps.level')}")
    shown = page.locator("#steps-shown")
    if (
        shown.get_attribute("role") != "status"
        or shown.inner_text().strip() != f"Showing {len(rows)} of {total} steps"
    ):
        issues.append(f"count: {shown.inner_text()!r}")
    page.locator("#f-q").fill("9.1.4")
    settle(page)
    if page.evaluate("document.activeElement && document.activeElement.id") != "f-q":
        issues.append("typing in the search field moved the focus")
    rows = _steps(page)
    if not rows or any(not r["step"].startswith("9.1.4") or r["level"] != "AA" for r in rows):
        issues.append(f"search + level: {rows}")
    page.locator('[data-sort="steps:step"]').click()
    page.locator('[data-sort="steps:step"]').click()
    settle(page)
    sorted_rows = [r["step"] for r in _steps(page)]
    if sorted_rows != sorted([r["step"] for r in rows], key=_num, reverse=True):
        issues.append(f"sorting the filtered rows: {sorted_rows}")
    url = page.url
    page.close()
    page = open_page(url.removeprefix(open_page.base_url))
    settle(page)
    page.wait_for_selector("#steps tbody tr")
    if page.input_value("#f-q") != "9.1.4" or page.input_value("#f-level") != "AA":
        issues.append("a link does not restore the filters")
    if [r["step"] for r in _steps(page)] != sorted_rows:
        issues.append("a link does not restore the rows")
    page.locator("#f-q").fill("no such step")
    settle(page)
    if "No step matches the filters." not in page.locator("#steps tbody").inner_text():
        issues.append("no empty state when nothing matches")
    assert_no_issues(issues, "accessibility [en]", "steps-filters")


@pytest.mark.bitv("9.1.3.1", "9.1.4.10", "9.2.1.1", "9.4.1.2")
def test_test_names_behind_a_nested_disclosure(open_page) -> None:
    """An opened step shows "Show N tests" (closed, by keyboard), then the
    names as a list, one per line, broken only after "_" at phone width;
    both disclosures stay open across a sort."""
    page, _ = _open(open_page, viewport={"width": 360, "height": 800})
    issues: list[str] = []
    # the step with the most test names
    best = page.evaluate("""() => { let b = null, n = -1;
      for (const s of document.querySelectorAll('#steps td.ttl')) {
        const m = (s.textContent.match(/test_/g) || []).length; if (m > n) { n = m; b = s; } }
      return b && b.querySelector('.disclosure').getAttribute('aria-controls'); }""")
    if not best:
        pytest.fail("no step with test names")
    row = page.locator(f'#steps button[aria-controls="{best}"]')
    row.focus()
    page.keyboard.press("Enter")
    settle(page)
    tb = page.locator(f"#{best} .tnames-b")
    if tb.count() != 1:
        pytest.fail("the opened step has no tests disclosure")
    if tb.get_attribute("aria-expanded") != "false":
        issues.append("the tests disclosure is not closed by default")
    # the visible label; the step goes into the accessible name only, so the
    # buttons of different steps are told apart (LLM review, 9.2.4.6)
    label = page.evaluate(
        "(id) => document.querySelector('#' + id + ' .tnames-b .t').firstChild.textContent", best
    ).strip()
    step = page.evaluate(
        "(id) => document.querySelector('#steps button[aria-controls=\"' + id + '\"]').closest('tr').querySelector('th').textContent.trim()",
        best,
    )
    name = page.evaluate(
        "(id) => document.querySelector('#' + id + ' .tnames-b').textContent.replace(/\\s+/g, ' ').trim()",
        best,
    )
    names = page.locator(f"#{best} .tnames li")
    tb.focus()
    page.keyboard.press("Enter")
    settle(page)
    if tb.get_attribute("aria-expanded") != "true":
        issues.append("Enter does not open the tests disclosure")
    if (
        page.evaluate(
            "document.activeElement && document.activeElement.classList.contains('tnames-b')"
        )
        is not True
    ):
        issues.append("the focus left the tests button")
    n = names.count()
    if n < 2 or label != f"Show {n} tests":
        issues.append(f"label {label!r} for {n} names")
    if not name.startswith(label) or not step or step not in name:
        issues.append(f"the tests button's name {name!r} does not name its step {step!r}")
    region = tb.get_attribute("aria-controls") or ""
    lines = page.evaluate(BREAKS_JS, region)
    if lines["broken"]:
        issues.append(f"test names break inside a word: {lines['broken']}")
    if not lines["wrapped"]:
        issues.append("no test name wraps at 360 px: the check proves nothing")
    page.locator('[data-sort="steps:level"]').click()
    settle(page)
    if (
        page.locator(f'#steps button[aria-controls="{best}"]').get_attribute("aria-expanded")
        != "true"
    ):
        issues.append("the step closed after a sort")
    if (
        page.locator(f'#steps button[aria-controls="{region}"]').get_attribute("aria-expanded")
        != "true"
    ):
        issues.append("the tests disclosure closed after a sort")
    without = page.evaluate("""() => Array.from(document.querySelectorAll('#steps td.ttl'))
      .filter((td) => !/Automated tests:.*\\d+ run/.test(td.textContent) && td.querySelector('.tnames-b')).length""")
    if without:
        issues.append(f"{without} steps without tests have a tests disclosure")
    assert_no_issues(issues, "accessibility [en]", "steps-tests")
