"""Interactive HTML reports (Chart.js) for Synthetic Wardrobes benchmark."""

from __future__ import annotations

import html
import json
from pathlib import Path
from typing import Any

from engine_lab.synthetic_wardrobes.recommendations import build_recommendations


def _esc(x: Any) -> str:
    return html.escape("" if x is None else str(x), quote=True)


def _kpi_cards(m: dict[str, Any]) -> str:
    dup = m.get("duplicates") or {}
    cards = [
        ("Coverage", f"{m.get('coveragePct', m.get('wardrobeCoveragePct'))}%"),
        ("Variety", f"{m.get('varietyScore')}/100 ({m.get('varietyLabel')})"),
        ("Gini", str(m.get("giniIndex"))),
        ("Entropy", str(m.get("entropy"))),
        ("Duplicate rate", f"{dup.get('duplicateRatePct')}%"),
        ("Never used", str(m.get("neverUsedCount"))),
    ]
    parts = []
    for title, val in cards:
        parts.append(
            f'<div class="kpi"><div class="kpi-label">{_esc(title)}</div>'
            f'<div class="kpi-value">{_esc(val)}</div></div>'
        )
    return "\n".join(parts)


def _recs_html(notes: list[str]) -> str:
    if not notes:
        return "<p>Nessuna raccomandazione.</p>"
    lis = "".join(f"<li>{_esc(n)}</li>" for n in notes)
    return f"<ul class='recs'>{lis}</ul>"


def _table_items(rows: list[dict[str, Any]], *, empty: str = "—") -> str:
    if not rows:
        return f"<p>{_esc(empty)}</p>"
    head = (
        "<thead><tr><th>#</th><th>Id</th><th>Nome</th><th>Categoria</th>"
        "<th>Colore</th><th>Uses</th><th>%</th></tr></thead>"
    )
    body = ["<tbody>"]
    for i, row in enumerate(rows, start=1):
        body.append(
            "<tr>"
            f"<td>{i}</td>"
            f"<td><code>{_esc(row.get('id'))}</code></td>"
            f"<td>{_esc(row.get('nome'))}</td>"
            f"<td>{_esc(row.get('categoriaLabel') or row.get('categoria'))}</td>"
            f"<td>{_esc(row.get('colore'))}</td>"
            f"<td>{_esc(row.get('count'))}</td>"
            f"<td>{_esc(row.get('usagePct'))}%</td>"
            "</tr>"
        )
    body.append("</tbody>")
    return f'<table class="data">{head}{"".join(body)}</table>'


def _never_table(rows: list[dict[str, Any]]) -> str:
    if not rows:
        return "<p>Tutti i capi usati almeno una volta.</p>"
    head = (
        "<thead><tr><th>Id</th><th>Nome</th><th>Categoria</th>"
        "<th>Colore</th><th>Motivo</th></tr></thead>"
    )
    body = ["<tbody>"]
    for row in rows:
        body.append(
            "<tr>"
            f"<td><code>{_esc(row.get('id'))}</code></td>"
            f"<td>{_esc(row.get('nome'))}</td>"
            f"<td>{_esc(row.get('categoriaLabel') or row.get('categoria'))}</td>"
            f"<td>{_esc(row.get('colore'))}</td>"
            f"<td>{_esc(row.get('reason'))}</td>"
            "</tr>"
        )
    body.append("</tbody>")
    return f'<table class="data">{head}{"".join(body)}</table>'


def _chart_payload(m: dict[str, Any]) -> dict[str, Any]:
    detail = m.get("itemUsageDetail") or []
    # Top 20 items for bar chart readability
    top_items = sorted(detail, key=lambda r: -int(r.get("count") or 0))[:20]
    return {
        "categories": {
            "labels": [r.get("label") or r.get("key") for r in (m.get("categoryUsage") or [])],
            "values": [r.get("count") for r in (m.get("categoryUsage") or [])],
        },
        "colors": {
            "labels": [r.get("key") for r in (m.get("colorUsage") or [])],
            "values": [r.get("count") for r in (m.get("colorUsage") or [])],
        },
        "seasons": {
            "labels": [r.get("key") for r in (m.get("seasonUsage") or [])],
            "values": [r.get("count") for r in (m.get("seasonUsage") or [])],
        },
        "styles": {
            "labels": [r.get("key") for r in (m.get("styleUsage") or [])],
            "values": [r.get("count") for r in (m.get("styleUsage") or [])],
        },
        "items": {
            "labels": [r.get("nome") or r.get("id") for r in top_items],
            "values": [r.get("count") for r in top_items],
        },
        "summary": {
            "coverage": m.get("coveragePct", m.get("wardrobeCoveragePct")),
            "variety": m.get("varietyScore"),
            "gini": m.get("giniIndex"),
            "entropy": m.get("entropy"),
            "duplicateRate": (m.get("duplicates") or {}).get("duplicateRatePct"),
        },
    }


_CSS = """
:root {
  --bg: #0f1419;
  --panel: #1a222c;
  --text: #e8eef4;
  --muted: #8b9aab;
  --accent: #3d9cf0;
  --border: #2a3542;
  --good: #3ecf8e;
  --warn: #f0b429;
}
* { box-sizing: border-box; }
body {
  margin: 0; font-family: "Segoe UI", system-ui, sans-serif;
  background: var(--bg); color: var(--text); line-height: 1.45;
}
header {
  padding: 1.5rem 2rem; border-bottom: 1px solid var(--border);
  background: linear-gradient(135deg, #15202b, #1a2a3a);
}
header h1 { margin: 0 0 0.35rem; font-size: 1.55rem; font-weight: 650; }
header p { margin: 0; color: var(--muted); font-size: 0.95rem; }
main { padding: 1.25rem 2rem 3rem; max-width: 1200px; margin: 0 auto; }
h2 { font-size: 1.15rem; margin: 1.75rem 0 0.75rem; border-bottom: 1px solid var(--border); padding-bottom: 0.35rem; }
.kpi-grid {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
  gap: 0.75rem; margin: 1rem 0;
}
.kpi {
  background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
  padding: 0.85rem 1rem;
}
.kpi-label { color: var(--muted); font-size: 0.75rem; text-transform: uppercase; letter-spacing: 0.04em; }
.kpi-value { font-size: 1.25rem; font-weight: 650; margin-top: 0.25rem; color: var(--accent); }
.charts {
  display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr));
  gap: 1rem;
}
.chart-card {
  background: var(--panel); border: 1px solid var(--border); border-radius: 10px;
  padding: 1rem;
}
.chart-card h3 { margin: 0 0 0.75rem; font-size: 0.95rem; color: var(--muted); font-weight: 600; }
.chart-wrap { position: relative; height: 260px; }
.chart-wrap.tall { height: 360px; }
table.data {
  width: 100%; border-collapse: collapse; font-size: 0.88rem;
  background: var(--panel); border-radius: 10px; overflow: hidden;
  border: 1px solid var(--border);
}
table.data th, table.data td {
  padding: 0.5rem 0.65rem; text-align: left; border-bottom: 1px solid var(--border);
}
table.data th { color: var(--muted); font-weight: 600; font-size: 0.75rem; text-transform: uppercase; }
table.data code { font-size: 0.8rem; color: var(--accent); }
.recs { padding-left: 1.2rem; }
.recs li { margin: 0.35rem 0; }
.nav { margin-top: 0.75rem; }
.nav a { color: var(--accent); text-decoration: none; margin-right: 1rem; }
.nav a:hover { text-decoration: underline; }
.meta { color: var(--muted); font-size: 0.85rem; }
footer { color: var(--muted); font-size: 0.8rem; margin-top: 2rem; }
"""


_JS = """
function mkChart(id, type, labels, values, opts) {
  const el = document.getElementById(id);
  if (!el) return;
  const colors = [
    '#3d9cf0','#3ecf8e','#f0b429','#e85d75','#9b7bff',
    '#2dd4bf','#fb923c','#94a3b8','#38bdf8','#a3e635'
  ];
  new Chart(el, {
    type: type,
    data: {
      labels: labels,
      datasets: [{
        label: opts.label || '',
        data: values,
        backgroundColor: type === 'doughnut' || type === 'pie'
          ? labels.map((_, i) => colors[i % colors.length])
          : (opts.color || colors[0]),
        borderWidth: 0,
        borderRadius: type === 'bar' ? 4 : 0,
      }]
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        legend: { display: type !== 'bar', labels: { color: '#8b9aab' } },
        title: { display: false }
      },
      scales: type === 'bar' ? {
        x: { ticks: { color: '#8b9aab', maxRotation: 45, minRotation: 0 }, grid: { color: '#2a3542' } },
        y: { ticks: { color: '#8b9aab' }, grid: { color: '#2a3542' }, beginAtZero: true }
      } : undefined,
      indexAxis: opts.indexAxis || 'x'
    }
  });
}

document.addEventListener('DOMContentLoaded', () => {
  const D = window.BENCHMARK_DATA || {};
  mkChart('chartCategories', 'doughnut', D.categories?.labels || [], D.categories?.values || [], { label: 'Categorie' });
  mkChart('chartColors', 'bar', D.colors?.labels || [], D.colors?.values || [], { label: 'Colori', color: '#3ecf8e' });
  mkChart('chartSeasons', 'doughnut', D.seasons?.labels || [], D.seasons?.values || [], { label: 'Stagioni' });
  mkChart('chartStyles', 'bar', D.styles?.labels || [], D.styles?.values || [], { label: 'Stili', color: '#9b7bff' });
  mkChart('chartItems', 'bar', D.items?.labels || [], D.items?.values || [], { label: 'Capi', color: '#3d9cf0', indexAxis: 'y' });
});
"""


def write_wardrobe_html(path: Path, result: dict[str, Any]) -> None:
    m = result.get("metrics") or {}
    notes = result.get("recommendations") or build_recommendations(m)
    chart_data = _chart_payload(m)
    name = m.get("wardrobeName") or result.get("wardrobeId")
    dup = m.get("duplicates") or {}

    doc = f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Benchmark — {_esc(name)}</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>{_CSS}</style>
</head>
<body>
  <header>
    <h1>Synthetic Wardrobes — {_esc(name)}</h1>
    <p class="meta">id={_esc(result.get('wardrobeId'))} · created={_esc(result.get('createdAt'))} · generations={_esc(result.get('generationCount'))}</p>
    <div class="nav"><a href="../index.html">← Aggregate</a><a href="report.md">Markdown</a></div>
  </header>
  <main>
    <h2>Executive Summary</h2>
    <div class="kpi-grid">{_kpi_cards(m)}</div>

    <h2>Outfit Statistics</h2>
    <p class="meta">
      Theoretical: <strong>{_esc(m.get('theoreticalCombinations', m.get('theoreticalPossible')))}</strong> ·
      Valid: <strong>{_esc(m.get('validCombinations', m.get('validOutfits')))}</strong> ·
      Displayed: <strong>{_esc(m.get('displayedOutfits', m.get('shownOutfits')))}</strong> ·
      Unique: <strong>{_esc(m.get('uniqueOutfits'))}</strong> ·
      Mean score: <strong>{_esc(m.get('meanScore'))}</strong>
    </p>
    <p class="meta">
      Identical duplicates: {_esc(dup.get('identicalCount'))} ({_esc(dup.get('identicalRatePct'))}%) ·
      Near-identical pairs (≥75%): {_esc(dup.get('nearIdenticalPairCount'))} ({_esc(dup.get('nearIdenticalPairRatePct'))}%)
    </p>

    <h2>Distributions</h2>
    <div class="charts">
      <div class="chart-card"><h3>Category usage</h3><div class="chart-wrap"><canvas id="chartCategories"></canvas></div></div>
      <div class="chart-card"><h3>Color usage</h3><div class="chart-wrap"><canvas id="chartColors"></canvas></div></div>
      <div class="chart-card"><h3>Season usage</h3><div class="chart-wrap"><canvas id="chartSeasons"></canvas></div></div>
      <div class="chart-card"><h3>Style usage</h3><div class="chart-wrap"><canvas id="chartStyles"></canvas></div></div>
    </div>

    <h2>Item usage (top 20)</h2>
    <div class="chart-card"><div class="chart-wrap tall"><canvas id="chartItems"></canvas></div></div>

    <h2>Most Used Items</h2>
    {_table_items(m.get('top10MostUsed') or [])}

    <h2>Least Used Items</h2>
    {_table_items(m.get('top10LeastUsed') or [])}

    <h2>Never Used Items</h2>
    {_never_table(m.get('neverUsedItems') or [])}

    <h2>Recommendations</h2>
    {_recs_html(notes)}

    <footer>Engine Lab · Synthetic Wardrobes · read-only benchmark (no outfit engine changes)</footer>
  </main>
  <script>window.BENCHMARK_DATA = {json.dumps(chart_data, ensure_ascii=False)};</script>
  <script>{_JS}</script>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")


def write_aggregate_html(path: Path, summary: dict[str, Any]) -> None:
    rows_html = []
    wardrobes_charts: list[dict[str, Any]] = []
    for row in summary.get("results") or []:
        m = row.get("metrics") or {}
        dup = m.get("duplicates") or {}
        wid = row.get("wardrobeId")
        name = m.get("wardrobeName") or wid
        href = f"{_esc(wid)}/index.html"
        rows_html.append(
            "<tr>"
            f'<td><a href="{href}">{_esc(name)}</a></td>'
            f"<td>{_esc(m.get('itemCount'))}</td>"
            f"<td>{_esc(m.get('coveragePct', m.get('wardrobeCoveragePct')))}%</td>"
            f"<td>{_esc(m.get('varietyScore'))}/100 ({_esc(m.get('varietyLabel'))})</td>"
            f"<td>{_esc(m.get('giniIndex'))}</td>"
            f"<td>{_esc(m.get('entropy'))}</td>"
            f"<td>{_esc(dup.get('duplicateRatePct'))}%</td>"
            f"<td>{_esc(m.get('neverUsedCount'))}</td>"
            "</tr>"
        )
        wardrobes_charts.append(
            {
                "id": wid,
                "name": name,
                "coverage": m.get("coveragePct", m.get("wardrobeCoveragePct")),
                "variety": m.get("varietyScore"),
                "gini": m.get("giniIndex"),
                "entropy": m.get("entropy"),
                "dup": dup.get("duplicateRatePct"),
            }
        )

    rec_blocks = []
    for row in summary.get("results") or []:
        m = row.get("metrics") or {}
        name = m.get("wardrobeName") or row.get("wardrobeId")
        notes = build_recommendations(m)
        rec_blocks.append(f"<h3>{_esc(name)}</h3>{_recs_html(notes)}")

    chart_json = json.dumps({"wardrobes": wardrobes_charts}, ensure_ascii=False)

    doc = f"""<!DOCTYPE html>
<html lang="it">
<head>
  <meta charset="utf-8"/>
  <meta name="viewport" content="width=device-width, initial-scale=1"/>
  <title>Synthetic Wardrobes — Aggregate</title>
  <script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
  <style>{_CSS}</style>
</head>
<body>
  <header>
    <h1>Synthetic Wardrobes — Aggregate Benchmark</h1>
    <p class="meta">created={_esc(summary.get('createdAt'))} · out={_esc(summary.get('outDir'))}</p>
    <div class="nav"><a href="aggregate_report.md">Markdown</a></div>
  </header>
  <main>
    <h2>Executive Summary</h2>
    <table class="data">
      <thead><tr>
        <th>Wardrobe</th><th>Items</th><th>Coverage</th><th>Variety</th>
        <th>Gini</th><th>Entropy</th><th>Dup%</th><th>Never used</th>
      </tr></thead>
      <tbody>{"".join(rows_html)}</tbody>
    </table>

    <h2>Comparison</h2>
    <div class="charts">
      <div class="chart-card"><h3>Coverage %</h3><div class="chart-wrap"><canvas id="aggCoverage"></canvas></div></div>
      <div class="chart-card"><h3>Variety Score</h3><div class="chart-wrap"><canvas id="aggVariety"></canvas></div></div>
      <div class="chart-card"><h3>Gini Index</h3><div class="chart-wrap"><canvas id="aggGini"></canvas></div></div>
      <div class="chart-card"><h3>Duplicate rate %</h3><div class="chart-wrap"><canvas id="aggDup"></canvas></div></div>
    </div>

    <h2>Recommendations</h2>
    {"".join(rec_blocks)}

    <footer>Engine Lab · Synthetic Wardrobes · open a wardrobe link for full charts</footer>
  </main>
  <script>window.AGG = {chart_json};</script>
  <script>
  document.addEventListener('DOMContentLoaded', () => {{
    const W = (window.AGG && window.AGG.wardrobes) || [];
    const labels = W.map(w => w.name);
    function bar(id, values, color) {{
      const el = document.getElementById(id);
      if (!el) return;
      new Chart(el, {{
        type: 'bar',
        data: {{ labels, datasets: [{{ data: values, backgroundColor: color, borderWidth: 0, borderRadius: 4 }}] }},
        options: {{
          responsive: true, maintainAspectRatio: false,
          plugins: {{ legend: {{ display: false }} }},
          scales: {{
            x: {{ ticks: {{ color: '#8b9aab' }}, grid: {{ color: '#2a3542' }} }},
            y: {{ ticks: {{ color: '#8b9aab' }}, grid: {{ color: '#2a3542' }}, beginAtZero: true }}
          }}
        }}
      }});
    }}
    bar('aggCoverage', W.map(w => w.coverage), '#3d9cf0');
    bar('aggVariety', W.map(w => w.variety), '#3ecf8e');
    bar('aggGini', W.map(w => w.gini), '#f0b429');
    bar('aggDup', W.map(w => w.dup), '#e85d75');
  }});
  </script>
</body>
</html>
"""
    path.write_text(doc, encoding="utf-8")
