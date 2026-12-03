"""Cost model: manual vs. AI-assisted chord sheets, upfront cost, payback, timeline.

Every number is an assumption from the table below (low / mid / high), with its source.
Writes cost_estimation/cost_analysis.md, cost_estimation/timeline_estimate.md and dashboard/data/cost_per_sheet.csv.

    .venv/bin/python cost_estimation/cost_model.py
"""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RESULTS = ROOT / "evaluation/results"

# Measured inputs (benchmarks in evaluation/, n8n run 3952)
review = pd.read_csv(RESULTS / "review_share.csv")
sample = json.loads((ROOT / "n8n/samples/pipeline_output_hila.json").read_text())
CHORDS_PER_SONG = round(review["chords"].median())                  # full-band Jamendo songs
FLAGGED_SHARE = review["flagged_share"].median()
# True lyric words per song (median over JamendoLyrics): WER is measured against these.
WORDS_PER_SONG = round(pd.Series([
    len((ROOT / "data/raw/jamendolyrics/repo/lyrics" / f"{Path(f).stem}.words.txt").read_text().split())
    for f in pd.read_csv(ROOT / "data/raw/jamendolyrics/repo/JamendoLyrics.csv")["Filepath"]]).median())
PIPELINE_MIN = round(sum(sample["stats"][k] for k in ("separation_s", "lyrics_s", "chords_s")) / 60, 1)

# name: (pessimistic, expected, optimistic, unit, source) for how well the AI does.
# Business inputs (manual hours, rate, volume) stay at the expected value in all three
# scenarios; their effect is shown separately in the sensitivity table.
A = {
    "manual_hours":        (1.0, 1.5, 2.0, "h per sheet", "Client estimate (1–2 h)"),
    "rate":                (15, 25, 45, "€/h", "Marketplace research: Upwork $14–56/h, forums $15–100/h, Replica 80 CAD/h"),
    "sheets_per_month":    (400, 400, 400, "sheets", "Assumption: 20 freelancers × 20 sheets; validate with Chleo"),
    "listen_min":          (10, 8, 6, "min per sheet", "Assumption: one full listen + spot checks (~2× song length)"),
    "chord_error_rate":    (0.25, 0.15, 0.10, "share of chords", "GuitarSet: 0.90 pop/rock, 0.76 overall; full mixes harder (hard-case set pending)"),
    "min_per_chord_fix":   (1.5, 1.0, 0.75, "min", "Assumption"),
    "wer":                 (0.35, 0.28, 0.20, "share of words", "Lyrics benchmark (12 songs, 4 languages; Whisper medium + Demucs on Modal, 2026-11-30): corpus WER 0.28; English 0.35; German 0.13–Spanish 0.25 best"),
    "min_per_word_fix":    (0.35, 0.25, 0.15, "min", "Assumption: misheard words are often fixed a line at a time"),
    "format_min":          (5, 3, 2, "min per sheet", "Assumption: check section labels and line breaks"),
    "compute_eur":         (0.06, 0.03, 0.005, "€ per sheet", "Measured on Modal L4 (2026-11-28): 16.6 s GPU per new song at ~$0.94/h → €0.004 when songs run back to back; ~€0.045 for a song sent alone (container start + 2 min idle). Expected = mix of both (decision D2)"),
    "llm_eur":             (0.01, 0.005, 0.001, "€ per sheet", "Measured 487 in / 43 out tokens per song (n8n run 3952)"),
    "hosting_eur_month":   (120, 60, 30, "€ per month", "Web app hosting + monitoring; Modal has no fixed fee and scales to zero (D2). Kept conservative"),
    "dev_days":            (40, 30, 22, "person-days", "Breakdown below"),
    "day_rate":            (650, 500, 400, "€ per day", "Assumption: freelance developer, EU"),
    "eval_songs":          (50, 50, 50, "songs", "Pilot test set from Chleo's catalogue, labelled by freelancers"),
    "legal_eur":           (3500, 2000, 1000, "€", "Assumption: DPA with AI providers, AI Act / GDPR check"),
    "contingency":         (0.25, 0.20, 0.15, "share", "Standard buffer"),
    "maintenance_days_month": (3, 2, 1, "person-days per month", "Assumption: model and dependency updates, monitoring review, freelancer support after rollout"),
}
SCEN = {"pessimistic": 0, "expected": 1, "optimistic": 2}
BUSINESS = ("manual_hours", "rate", "sheets_per_month")   # held at the expected value

BUILD = [  # task, person-days (mid case; scaled to dev_days per scenario)
    ("Discovery: catalogue formats, CMS, freelancer workflow", 3),
    ("Pipeline service: harden, containerise, deploy (FastAPI)", 8),
    ("Review tool: show flags and confidence in the editor", 6),
    ("Integration: CMS, publishing, notifications", 4),
    ("Evaluation on Chleo's catalogue (50 songs) + LangSmith monitoring", 4),
    ("Pilot support, freelancer training, documentation", 5),
]

TIMELINE = [
    ("0. Discovery", "Weeks 1–2", "Map the current workflow, measure today's time per sheet on 10 songs, sign DPAs"),
    ("1. Build", "Weeks 3–6", "Pipeline service, review tool, CMS integration, evaluation on 50 catalogue songs"),
    ("2. Pilot", "Weeks 7–12", "3 freelancers, ~100 songs; measure review time, accuracy after review, freelancer feedback"),
    ("3. Go / no-go", "Week 13", "Decision on the pilot KPIs: review time ≥ 50% below manual, accuracy unchanged"),
    ("4. Rollout", "Weeks 14–17", "All 20 freelancers; monitoring dashboard; corrections logged for later fine-tuning"),
]


def scenario(s, **override):
    v = {k: (a[1] if k in BUSINESS else a[SCEN[s]]) for k, a in A.items()}
    v.update(override)
    manual_min = v["manual_hours"] * 60
    chord_fix = CHORDS_PER_SONG * v["chord_error_rate"] * v["min_per_chord_fix"]
    word_fix = WORDS_PER_SONG * v["wer"] * v["min_per_word_fix"]
    review_min = v["listen_min"] + chord_fix + word_fix + v["format_min"]
    manual_eur = manual_min / 60 * v["rate"]
    ai_eur = review_min / 60 * v["rate"] + v["compute_eur"] + v["llm_eur"]
    n = v["sheets_per_month"]
    saving_month = (manual_eur - ai_eur) * n - v["hosting_eur_month"]
    build = v["dev_days"] * v["day_rate"]
    eval_cost = v["eval_songs"] * v["manual_hours"] * v["rate"]
    upfront = (build + eval_cost + v["legal_eur"]) * (1 + v["contingency"])
    return {
        "scenario": s, "manual_min": manual_min, "review_min": review_min,
        "listen_min": v["listen_min"], "chord_fix_min": chord_fix, "word_fix_min": word_fix,
        "format_min": v["format_min"], "time_saved_pct": 1 - review_min / manual_min,
        "manual_eur": manual_eur, "ai_eur": ai_eur, "saving_per_sheet": manual_eur - ai_eur,
        "saving_month": saving_month, "saving_year": saving_month * 12,
        "build_eur": build, "eval_eur": eval_cost, "legal_eur": v["legal_eur"],
        "contingency_eur": (build + eval_cost + v["legal_eur"]) * v["contingency"],
        "upfront_eur": upfront, "payback_months": upfront / saving_month if saving_month > 0 else None,
        "roi_year1_pct": (saving_month * 12 - upfront) / upfront * 100,
        "capacity_x": manual_min / review_min, "sheets_per_month": n,
    }


# Share of the monthly saving realised in each week of the project (timeline below): nothing during
# discovery and build, the 3 pilot freelancers (3 of 20) during the pilot, a 4-week ramp during rollout.
def adoption(week):
    if week <= 6:
        return 0.0
    if week <= 13:
        return 3 / 20
    if week <= 17:
        return (week - 13) / 4
    return 1.0


def horizon(s, months):
    """ROI over a horizon, with the ramp-up and ongoing costs: ROI = net benefit / total cost × 100."""
    v = {k: (a[1] if k in BUSINESS else a[SCEN[s]]) for k, a in A.items()}
    r = scenario(s)
    weeks = round(months * 52 / 12)
    per_week = 12 / 52
    n = v["sheets_per_month"]
    labour_saving = (r["manual_eur"] - (r["review_min"] / 60 * v["rate"])) * n * per_week     # freelancer time, full adoption
    run_per_sheet = (v["compute_eur"] + v["llm_eur"]) * n * per_week
    benefit = run = maint = 0.0
    for w in range(1, weeks + 1):
        a = adoption(w)
        benefit += labour_saving * a
        run += run_per_sheet * a + (v["hosting_eur_month"] * per_week if w > 6 else 0)   # hosting from the pilot on
        maint += v["maintenance_days_month"] * v["day_rate"] * per_week if w > 17 else 0  # after rollout
    cost = r["upfront_eur"] + run + maint
    return {"months": months, "benefit": benefit, "upfront": r["upfront_eur"], "running": run, "maintenance": maint,
            "cost": cost, "net": benefit - cost, "roi_pct": (benefit - cost) / cost * 100}


def break_even_month(s):
    for m in range(1, 61):
        if horizon(s, m)["net"] >= 0:
            return m
    return None


R = {s: scenario(s) for s in SCEN}
H = {s: {m: horizon(s, m) for m in (12, 36)} for s in SCEN}
eur = lambda x: f"€{x:,.0f}"


def md():
    lo, mi, hi = R["pessimistic"], R["expected"], R["optimistic"]
    row = lambda label, key, f: f"| {label} | {f(lo[key])} | **{f(mi[key])}** | {f(hi[key])} |"
    mins = lambda x: f"{x:.0f} min"
    out = [
        "# Cost analysis",
        "",
        "*Generated by `cost_model.py`; change an assumption there and re-run. The three scenarios vary how well the AI "
        "does (error rates, fix times, running costs); hours per sheet, rate and volume are held at the expected value "
        "and tested separately under Sensitivity.*",
        "",
        "## Bottom line (expected case)",
        "",
        f"- A sheet takes **{mi['review_min']:.0f} min to review** instead of {mi['manual_min']:.0f} min to transcribe: "
        f"**{mi['time_saved_pct']:.0%} less time**, so the same 20 freelancers can handle **{mi['capacity_x']:.1f}×** as many songs.",
        f"- Cost per sheet falls from **{eur(mi['manual_eur'])} to {eur(mi['ai_eur'])}**. AI running cost is "
        f"about €{A['compute_eur'][1] + A['llm_eur'][1]:.2f} per sheet (GPU on Modal + LLM); the rest is freelancer review time.",
        f"- Upfront: **{eur(mi['upfront_eur'])}**. At {mi['sheets_per_month']} sheets a month that pays back in "
        f"**{mi['payback_months']:.1f} months** ({hi['payback_months']:.1f}–{lo['payback_months']:.1f} across the scenarios).",
        f"- If the AI does badly (pessimistic), review saves only {lo['time_saved_pct']:.0%} of the time, misses the pilot "
        f"target of 50%, and payback stretches to {lo['payback_months']:.0f} months. That's the risk the go / no-go gate "
        "in week 13 tests before the rollout money is spent.",
        "- The business inputs matter less than the AI's accuracy: even at 1 h per sheet and €15/h, expected AI "
        "performance pays back within a year (see Sensitivity).",
        "",
        "## Per sheet",
        "",
        "| | Pessimistic | Expected | Optimistic |",
        "| --- | --- | --- | --- |",
        row("Manual transcription", "manual_min", mins),
        row("AI-assisted review", "review_min", mins),
        row("… listen-through", "listen_min", mins),
        row("… fix wrong chords", "chord_fix_min", mins),
        row("… fix misheard words", "word_fix_min", mins),
        row("… check sections and layout", "format_min", mins),
        row("Time saved", "time_saved_pct", lambda x: f"{x:.0%}"),
        row("Cost, manual", "manual_eur", lambda x: f"€{x:.2f}"),
        row("Cost, AI-assisted (review + compute + LLM)", "ai_eur", lambda x: f"€{x:.2f}"),
        row("Saving per sheet", "saving_per_sheet", lambda x: f"€{x:.2f}"),
        "",
        f"Review time is built from measured error rates: {CHORDS_PER_SONG} chords per song (median, 79 full-band songs), "
        f"{WORDS_PER_SONG} lyric words per song (median, JamendoLyrics), chord error rate and Whisper WER from the benchmarks. "
        f"{FLAGGED_SHARE:.1%} of chords are flagged (median), which tells the reviewer where to look.",
        "",
        "## Hosting (measured)",
        "",
        "The audio models run as a serverless GPU endpoint on Modal (decision D2 in `plan/decisions.md`), called by the MVP web app.",
        "",
        "| | Laptop CPU | Modal L4 GPU |",
        "| --- | --- | --- |",
        "| One new song (3:54), all three models | ~97–180 s | **16.6 s** |",
        "| Same song again on a warm container | | 5.4 s |",
        "| First start of a fresh container (image copied to a new machine) | | ~6 min, once; later starts faster |",
        "| Cost per song, songs back to back | | ~€0.004 |",
        "| Cost per song, sent alone (start + 2 min idle) | | ~€0.045 |",
        f"| **At {A['sheets_per_month'][1]} sheets a month** | | **~€2–18** (vs. ~€550 for a GPU left on all month) |",
        "",
        "Hosting is under 1% of the monthly saving, so where the models run is a compliance and operations "
        "choice, not a cost one. Production needs EU-pinned compute (Modal paid plan or Scaleway); see D2.",
        "",
        "## Upfront cost",
        "",
        "| | Pessimistic | Expected | Optimistic |",
        "| --- | --- | --- | --- |",
        row("Build (person-days × day rate)", "build_eur", eur),
        row("Evaluation set: 50 catalogue songs labelled by freelancers", "eval_eur", eur),
        row("Legal and compliance (DPA, AI Act, GDPR)", "legal_eur", eur),
        row("Contingency", "contingency_eur", eur),
        row("**Total upfront**", "upfront_eur", eur),
        "",
        "Build breakdown (expected case, person-days):",
        "",
        "| Task | Days |",
        "| --- | --- |",
        *[f"| {t} | {d} |" for t, d in BUILD],
        f"| **Total** | **{sum(d for _, d in BUILD)}** |",
        "",
        "## Running cost and return",
        "",
        "| | Pessimistic | Expected | Optimistic |",
        "| --- | --- | --- | --- |",
        row("Net saving per month (after hosting)", "saving_month", eur),
        row("Net saving per year", "saving_year", eur),
        row("Payback", "payback_months", lambda x: f"{x:.1f} months" if x else "none"),
        row("ROI, year 1 = (net benefit − cost) / cost", "roi_year1_pct", lambda x: f"{x:,.0f}%"),
        row("Capacity with the same team", "capacity_x", lambda x: f"{x:.1f}×"),
        "",
        "## ROI over 12 and 36 months (with ramp-up and ongoing costs)",
        "",
        "The year-1 ROI above assumes the full saving from day one. This view follows the timeline: no saving during "
        "discovery and build (weeks 1–6), 3 of 20 freelancers during the pilot (weeks 7–13), a 4-week rollout ramp, "
        f"then the full saving. Ongoing costs: hosting from the pilot on, AI per sheet, and maintenance "
        f"({A['maintenance_days_month'][1]} person-days a month, expected) after rollout. "
        "ROI = net benefit / total cost × 100, where net benefit = value − total cost.",
        "",
        "| | Pessimistic | Expected | Optimistic |",
        "| --- | --- | --- | --- |",
        *[f"| {label} | " + " | ".join((f"**{f(H[s][m][k])}**" if s == "expected" else f(H[s][m][k])) for s in SCEN) + " |"
          for m in (12, 36) for label, k, f in (
              (f"{m} months: value (freelancer time saved)", "benefit", eur),
              (f"{m} months: total cost (upfront + running + maintenance)", "cost", eur),
              (f"{m} months: net benefit", "net", eur),
              (f"{m} months: **ROI**", "roi_pct", lambda x: f"{x:,.0f}%"))],
        "| Break-even (cumulative, incl. ramp-up) | " + " | ".join(
            (lambda b: f"month {b}" if b else "not within 5 years")(break_even_month(s)) for s in SCEN) + " |",
        "",
        "In the pessimistic case the go / no-go gate in week 13 stops the project before rollout, so the real loss is "
        "the upfront cost minus the pilot's small saving, not the 36-month figure.",
        "",
        "**How Chleo might use the saving:** grow the catalogue faster with the same freelancers rather than cut their "
        "hours. A small team that publishes 2× the songs is the competitive case; the ROI holds either way.",
        "",
        "## Sensitivity: hours per manual sheet × freelancer rate (expected AI performance)",
        "",
        "Net saving per year / payback:",
        "",
        "| Manual time | €15/h | €25/h | €45/h |",
        "| --- | --- | --- | --- |",
        *[f"| {h:g} h | " + " | ".join(
            (lambda r: f"{eur(r['saving_year'])} / " + (f"{r['payback_months']:.1f} mo" if r['payback_months'] else "no payback"))(
                scenario("expected", manual_hours=h, rate=rt)) for rt in (15, 25, 45)) + " |"
          for h in (1.0, 1.5, 2.0)],
        "",
        "Timeline and go / no-go gate: `timeline_estimate.md`.",
        "",
        "## Assumptions",
        "",
        "| Assumption | Pessimistic | Expected | Optimistic | Unit | Source |",
        "| --- | --- | --- | --- | --- | --- |",
        *[f"| {k} | {a[0]} | {a[1]} | {a[2]} | {a[3]} | {a[4]} |" for k, a in A.items()],
        "",
        "## What would change the result",
        "",
        "- **Sheets per month** scales the saving linearly; the payback is short at any realistic volume.",
        "- **Chord accuracy on full mixes** drives review time. The 10 hand-labelled Jamendo songs measure it.",
        "- **How freelancers are paid** (per hour vs. per sheet) decides whether the saving shows up as lower cost or more output.",
        "- Not included: publisher licence fees (needed with or without AI), and fine-tuning on freelancer corrections (pilot phase).",
    ]
    return "\n".join(out) + "\n"


def timeline_md():
    mi = R["expected"]
    out = [
        "# Timeline estimate",
        "",
        "*Generated by `cost_model.py`. Costs and assumptions: `cost_analysis.md`.*",
        "",
        "**About 4 months (17 weeks) from kick-off to all 20 freelancers on the new workflow.** "
        f"Build effort: {sum(d for _, d in BUILD)} person-days (expected case), spread over weeks 3–6 and pilot support.",
        "",
        "| Phase | When | What |",
        "| --- | --- | --- |",
        *[f"| {p} | {w} | {d} |" for p, w, d in TIMELINE],
        "",
        "## Go / no-go gate (week 13)",
        "",
        "The rollout money is only spent if the pilot shows:",
        "",
        "| KPI | Target | Why |",
        "| --- | --- | --- |",
        f"| Review time per sheet | ≥ 50% below manual (model expects {mi['time_saved_pct']:.0%}) | Below this, payback stretches past a year |",
        "| Accuracy after review | Same as today's manual sheets (spot check by a senior transcriber) | AI must not lower quality |",
        "| Freelancer feedback | Majority prefer reviewing to transcribing | Adoption; they are the users |",
        "| Guardrail | 100% of sheets hold exactly the models' chords and lyrics (decision D1) | Transparency, Chleo's main concern |",
        "",
        "If it fails: stop, or keep the pipeline only for the genres where it works (pop, rock, singer-songwriter).",
        "",
        "## What could delay it",
        "",
        "| Risk | Effect | Mitigation |",
        "| --- | --- | --- |",
        "| Catalogue audio rights / DPAs take longer | Discovery slips | Start legal in week 1; the pilot can use already-licensed songs |",
        "| CMS integration harder than expected | Build +1–2 weeks | Fall back to export/import (.txt / .cho, works in the MVP today) |",
        "| Accuracy on full mixes lower than on GuitarSet | Pilot fails the gate | Measure on 10 hand-labelled songs before the build starts |",
        "| Freelancers slow to adopt | Rollout slips | Involve the 3 pilot freelancers in the review-tool design |",
    ]
    return "\n".join(out) + "\n"


if __name__ == "__main__":
    (ROOT / "cost_estimation/cost_analysis.md").write_text(md())
    (ROOT / "cost_estimation/timeline_estimate.md").write_text(timeline_md())
    rows = []
    for s, r in R.items():
        rows += [{"scenario": s, "process": "Manual", "minutes": round(r["manual_min"]), "cost_eur": round(r["manual_eur"], 2)},
                 {"scenario": s, "process": "AI-assisted", "minutes": round(r["review_min"]), "cost_eur": round(r["ai_eur"], 2)}]
    pd.DataFrame(rows).to_csv(ROOT / "dashboard/data/cost_per_sheet.csv", index=False)
    print(pd.DataFrame(R).T[["review_min", "time_saved_pct", "manual_eur", "ai_eur", "saving_month",
                             "upfront_eur", "payback_months", "roi_year1_pct"]].round(2))
