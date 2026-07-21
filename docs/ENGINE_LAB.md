"""
# Engine Lab

Laboratorio permanente per osservare e analizzare il motore di styling (`outfit` + `quickpair`).

## Principi

- Schema unico `lab.v1` (`RunRecord`)
- Score numerico invariato: TraceSession registra i contributi, non li cambia
- Produzione: Lab attivo solo con `ENGINE_LAB=1`
- Inventario: fixture JSON (default) o Firestore (`--inventory firestore`)

## QA in un comando (consigliato)

Simula → raccoglie i run → Analyzer (evidence + reproduce) → report finding per severità:

```bash
python -m engine_lab
```

Equivalente esplicito:

```bash
python -m engine_lab qa --runs 10 --out lab_out/qa
```

Output principale sotto `--out` (default `lab_out/qa`):

| File | Contenuto |
|------|-----------|
| `runs.ndjson` / `summary.csv` | Dati simulazione |
| `report.json` / `report.md` | Diagnose completo |
| `findings.md` | Finding ordinati per severità (QA) |
| `evidence/repro_*.py` | Script di riproduzione |
| `qa_summary.json` | Riepilogo pipeline |

Opzioni utili: `--runs`, `--engine`, `--fixtures`, `--no-kb`, `--no-reproduce`, `--fail-on-gate`.

## Synthetic Wardrobes benchmark

Due guardaroba sintetici realistici (~50 capi) per stress-test automatico del motore
(senza modificarlo): `male_casual_50`, `female_casual_50`.

```bash
python -m engine_lab synthetic
# oppure
python -m engine_lab.synthetic_wardrobes --out lab_out/synthetic_wardrobes
```

Per ogni guardaroba esegue: generazione outfit, refresh, QuickPair, simulazione 30 giorni.
Report quality (read-only, nessun cambio al motore outfit):

- Markdown: `aggregate_report.md` + `<wardrobe>/report.md`
- HTML interattivo (Chart.js): `index.html` + `<wardrobe>/index.html`

KPI: Coverage, Variety Score (0–100), Gini, Entropy, duplicate / near-duplicate
(≥75% stessi capi), usage per capo/categoria/colore/stile/stagione, heatmap testuale,
raccomandazioni automatiche.

Fixture JSON: `fixtures/inventories/synthetic/` (non inclusi nel glob QA di default).

## Experiment battery (A/B one-factor)

Banco prova: stessa sim utenti, **un solo fattore** patchato per run (monkeypatch
lab-only — nessun fix permanente al motore).

```bash
python -m engine_lab.experiments --users 30 --days 90 --seed 42 --out lab_out/experiments_30x90
python -m engine_lab.experiments --list
```

Fattori: `baseline` | `enumeration` | `scoring` | `selection` | `recent_ids`.  
Output: `comparison.md` / `comparison.json` + cartella per esperimento.

## User simulator (comportamento + soddisfazione evidence-driven)


Simula 20–30 utenti virtuali per ≥60 giorni. Ogni delta di `satisfaction` /
`trust` / `engagement` / `frustration` / `churnRisk` è derivato solo da eventi
osservabili (ripetizione outfit, score motore, regen, accept/reject, gap di
apertura, …) e include `evidence.formula` + `deltas` ricostruibili.

```bash
python -m engine_lab.usersim --users 25 --days 60 --seed 42 --out lab_out/usersim
# oppure
python -m engine_lab usersim --users 25 --days 60 --out lab_out/usersim
```

Output:

| File | Contenuto |
|------|-----------|
| `cohort.json` | Personas + BehavioralProfile |
| `events.ndjson` | Timeline (`usersim.event.v1`) con evidence/deltas |
| `runs.ndjson` | RunRecord `lab.v1` dai core |
| `users/<id>/report.md` | Soddisfazione, retention, UX issues, abandonment |
| `aggregate_report.md` | KPI cohort, churn by reason, issue incidence |

Non modifica il motore MyVogue: chiama solo `run_outfit_core` / `run_quickpair_core`.

## Daily Outfit ritual simulator

Simula il rituale giornaliero V1 (sera → gen → mattina → feedback) con personas
dedicate: puntuali, distratti, notifiche off, wardrobe incompleto, plan changer,
passive default, skipper, never-opens.

La FSM condivisa vive in `engine_lab/daily_outfit/machine.py` (stessa usata dall’API
quando `DAILY_OUTFIT_V1=true`).

```bash
python -m engine_lab.daily_outfit --users 24 --days 21 --seed 42 --out lab_out/daily_outfit
# oppure
python -m engine_lab daily_outfit --users 24 --days 21 --out lab_out/daily_outfit
```

Output:

| File | Contenuto |
|------|-----------|
| `cohort.json` | Personas rituali |
| `events.ndjson` | Transizioni FSM + day summaries |
| `runs.ndjson` | RunRecord generazione outfit |
| `aggregate_report.md` | KPI + findings (technical / UX / retention) |
| `users/<id>/report.md` | Rollup per utente |

**Non ottimizzare il motore** finché questo report non mostra evidenze sufficienti.

## Layout

- `engine_lab/` — schema, context, adapters, exporters, inventory, engines, simulator, **usersim**, **daily_outfit**, analyzer, qa
- `fixtures/inventories/` — armadi riproducibili
- `lab_out/` — output (gitignored)

## Run singolo / batch (fixture) — solo simulazione

```bash
python -m engine_lab.simulator --engine both --fixtures fixtures/inventories/*.json --runs 1 --out lab_out/smoke --pretty-each
```

Migliaia di run (`--runs` = totale generazioni, non moltiplicatore matrice):

```bash
python -m engine_lab.simulator --engine both --fixtures fixtures/inventories/*.json --runs 1000 --seed-base 42 --out lab_out/batch_001 --formats ndjson,csv
```

## Firestore

```bash
python -m engine_lab.simulator.cli --inventory firestore --user-id USER --stagione primavera --engine both --runs 10 --out lab_out/fs_001
```

Solo lettura `clothingItems`; nessuna scrittura quote / suggestions.

## Analyzer

Metriche aggregate (legacy / compat):

```bash
python -m engine_lab.analyzer summary lab_out/batch_001/runs.ndjson --out lab_out/batch_001/summary.json
```

Diagnose (integrity + rule contradiction → evidence pack + auto-reproduce → `report.json` / `report.md` / `evidence/`):

```bash
python -m engine_lab.analyzer diagnose lab_out/smoke --out lab_out/smoke
python -m engine_lab.analyzer diagnose lab_out/smoke --fail-on-gate
python -m engine_lab.analyzer diagnose lab_out/smoke --no-reproduce
```

Ogni finding include:

- **Evidence pack** — input (request/inventory), output (selected/score), run coinvolte, funzione sospetta, log, script di riproduzione sotto `evidence/repro_*.py`
- **Confidence** — livello `high` | `medium` | `low` (calibrato anche dalla riproduzione)
- **Evidence Strength** — `strong` | `moderate` | `weak` | `none`
- **Reproduction** — `confirmed` | `confirmed_static` | `confirmed_offline` | `not_reproduced` | `failed` | `skipped`

Knowledge Base (ID permanenti, storia, new vs known → `lab_knowledge/kb.json` + `diff.json`):

```bash
python -m engine_lab.analyzer diagnose lab_out/smoke
python -m engine_lab.analyzer diagnose lab_out/smoke --fail-on-new
python -m engine_lab.analyzer kb list
python -m engine_lab.analyzer kb show KB-xxxxxxxxxxxx
python -m engine_lab.analyzer kb batches
python -m engine_lab.analyzer kb diff --batch-a BATCH_A --batch-b BATCH_B
python -m engine_lab.analyzer kb diff --report-a lab_out/a/report.json --report-b lab_out/b/report.json
python -m engine_lab.analyzer kb status KB-xxxxxxxxxxxx accepted --note "known limitation"
```

## API opzionale

```bash
set ENGINE_LAB=1
set ENGINE_LAB_OUT=lab_out/api
```

Le generazioni via HTTP scrivono NDJSON/JSON sotto `ENGINE_LAB_OUT` senza alterare la response client.
