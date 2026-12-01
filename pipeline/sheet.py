"""Pipeline output (timed chords + timed lyrics) -> draft chord sheet, with section labels from an LLM.

    place chords on words (code, by timestamp) -> LLM labels the sections (verse, chorus)
    -> assemble ChordPro / text sheet -> guardrail (the sheet holds exactly what the models heard)

Principle (plan/decisions.md, D1): the AI that hears the music is never overruled by the AI that
writes the text. The LLM sees numbered lyric lines only and returns labels + line numbers; it never
sees or writes a chord. Moved here from the n8n workflow so n8n, the MVP and the evaluation all run
the same code. Each step is a child run in the LangSmith trace.

The prompt lives in the LangSmith Prompt Hub (PROMPT_NAME, tag PROMPT_TAG), so it can be improved and
versioned without a deploy; the copy below is the fallback when the Hub can't be reached.
"""

import json
import re

from langsmith import traceable

MODEL = "gpt-5.4-mini"                      # same model as the Round 1 POC, so results stay comparable
PROMPT_NAME = "chord-sheet-section-labels"
PROMPT_TAG = "production"
EARLY = 0.25                                # a chord may land up to 0.25 s before its word

FALLBACK_SYSTEM = (
    "You label the sections of a song from its numbered lyric lines.\n"
    "Return JSON only, in this shape: {\"sections\": [{\"label\": \"Verse 1\", \"first_line\": 0}, ...]}\n"
    "- Labels: Intro, Verse 1, Verse 2, ..., Pre-chorus, Chorus, Bridge, Outro.\n"
    "- first_line is the number of the line where the section starts, in ascending order.\n"
    "- Lines that repeat (or nearly repeat) usually belong to the chorus.\n"
    "- Return only section labels and line numbers: no lyrics, no chords."
)
FALLBACK_HUMAN = "{{payload}}"

CHORD_TAG = re.compile(r"\[([^\]]+)\]")


def _tag(c):
    return f"[{c['chord']}{'*' if c['needs_review'] else ''}]"


@traceable(run_type="tool", name="Place chords on words (code)")
def place_chords(result):
    """Each chord goes before the word being sung when it starts. Timestamps only, no LLM."""
    chords = [c for c in result["chords"] if c["chord"] != "N.C."]
    review = [{"time": c["start"], "chord": c["chord"], "confidence": c["confidence"]}
              for c in chords if c["needs_review"]]
    lines = [{**l, "words": []} for l in result["lines"]]
    for w in result["words"] if lines else []:     # each word belongs to the last line starting at or before it
        li = 0
        while li + 1 < len(lines) and lines[li + 1]["start"] <= w["start"] + 0.01:
            li += 1
        lines[li]["words"].append(w)

    on_word = [{} for _ in lines]                  # on_word[line][word index] = [chord numbers]
    trailing = [[] for _ in lines]                 # chords after the last word of a line
    between = [[] for _ in range(len(lines) + 1)]  # instrumental chords before line i (last: outro)
    for k, c in enumerate(chords):
        li = next((i for i, l in enumerate(lines) if l["start"] - EARLY <= c["start"] < l["end"]), -1)
        if li < 0:
            nxt = next((i for i, l in enumerate(lines) if l["start"] > c["start"]), len(lines))
            between[nxt].append(k)
            continue
        wi = next((i for i, w in enumerate(lines[li]["words"]) if w["start"] >= c["start"] - EARLY), -1)
        if wi < 0:
            trailing[li].append(k)
        else:
            on_word[li].setdefault(wi, []).append(k)

    def tags(ks):
        return [_tag(chords[k]) for k in ks]

    body, layout = [], []      # body: ChordPro text lines; layout: the same, structured, for the demo page
    for i, l in enumerate(lines):
        if between[i]:
            body.append({"kind": "instrumental", "line": i, "text": " ".join(tags(between[i]))})
            layout.append({"kind": "instrumental", "line": i, "chords": between[i]})
        sung = (" ".join("".join(tags(on_word[i].get(wi, []))) + w["word"] for wi, w in enumerate(l["words"]))
                if l["words"] else l["text"])
        body.append({"kind": "lyric", "line": i, "text": " ".join([sung, *tags(trailing[i])])})
        words = ([{"w": w["word"], "t": w["start"], "c": on_word[i].get(wi, [])} for wi, w in enumerate(l["words"])]
                 if l["words"] else [{"w": l["text"], "t": l["start"], "c": []}])
        layout.append({"kind": "lyric", "line": i, "start": l["start"], "end": l["end"], "words": words,
                       "trailing": trailing[i]})
    if between[len(lines)]:
        body.append({"kind": "instrumental", "line": len(lines), "text": " ".join(tags(between[len(lines)]))})
        layout.append({"kind": "instrumental", "line": len(lines), "chords": between[len(lines)]})
    return {"body": body, "layout": layout, "review": review,
            "chords": [{"chord": c["chord"], "start": c["start"], "end": c["end"], "confidence": c["confidence"],
                        "review": c["needs_review"]} for c in chords],   # what layout's chord numbers point to
            "lyric_lines": [{"n": i, "text": l["text"]} for i, l in enumerate(lines)],   # all the LLM sees
            "expected_chords": [c["chord"] for c in chords],
            "expected_words": [w["word"] for w in result["words"]]}


def section_prompt():
    """The prompt tagged PROMPT_TAG in the LangSmith Prompt Hub, or the embedded copy if that fails."""
    try:
        from langsmith import Client
        commit = Client().pull_prompt_commit(f"{PROMPT_NAME}:{PROMPT_TAG}")
        msgs = [m["kwargs"]["prompt"]["kwargs"]["template"] for m in commit.manifest["kwargs"]["messages"]]
        if len(msgs) == 2 and "first_line" in msgs[0] and "{{payload}}" in msgs[1]:
            return msgs[0], msgs[1], {"name": PROMPT_NAME, "tag": PROMPT_TAG, "source": "LangSmith Prompt Hub",
                                      "commit": commit.commit_hash[:8]}
    except Exception:   # a missing prompt must never stop a sheet
        pass
    return FALLBACK_SYSTEM, FALLBACK_HUMAN, {"name": PROMPT_NAME, "tag": PROMPT_TAG,
                                             "source": "embedded fallback (LangSmith prompt not available)",
                                             "commit": None}


def clean_sections(sections, n_lines):
    """Keep only well-formed labels; strip brackets/braces so a label can't smuggle in a chord."""
    out = []
    for s in sections if isinstance(sections, list) else []:
        fl = s.get("first_line") if isinstance(s, dict) else None
        if isinstance(s, dict) and isinstance(s.get("label"), str) and type(fl) is int and 0 <= fl < n_lines:
            out.append({"label": re.sub(r"[\[\]{}]", "", s["label"]).strip()[:30], "first_line": fl})
    return out


@traceable(run_type="chain", name="Label sections (LLM)")
def label_sections(title, lyric_lines, system=None, human=None, model=MODEL):
    """Ask the LLM for section labels. Returns (sections, llm info); never raises."""
    if system is None:
        system, human, _ = section_prompt()
    payload = json.dumps({"title": title, "lines": lyric_lines}, ensure_ascii=False, separators=(",", ":"))
    info = {"model": model, "input_tokens": None, "output_tokens": None, "output_valid": False}
    try:
        from langsmith.wrappers import wrap_openai
        from openai import OpenAI

        resp = wrap_openai(OpenAI()).chat.completions.create(
            model=model, max_completion_tokens=16000, response_format={"type": "json_object"},
            messages=[{"role": "system", "content": system},
                      {"role": "user", "content": (human or FALLBACK_HUMAN).replace("{{payload}}", payload)}])
        text = resp.choices[0].message.content or ""
        info.update(model=resp.model, input_tokens=resp.usage.prompt_tokens, output_tokens=resp.usage.completion_tokens)
    except Exception as e:   # no key, timeout, API error: the sheet still comes out, without labels
        info["error"] = f"{type(e).__name__}: {e}"[:200]
        return [], info
    try:
        raw = json.loads(text[text.index("{"): text.rindex("}") + 1]).get("sections", [])
        info["output_valid"] = True
    except (ValueError, AttributeError):
        raw = []
    sections = clean_sections(raw, len(lyric_lines))
    info["dropped"] = (len(raw) if isinstance(raw, list) else 1) - len(sections)   # malformed or out-of-range entries
    return sections, info


def _mmss(t):
    m, s = divmod(round(t), 60)
    return f"{m}:{s:02d}"


def chords_over(line):
    """'[G]Hello [D]world' -> ['G     D', 'Hello world']: the classic chords-above-lyrics layout."""
    lyric = chords = ""
    last = 0
    for m in CHORD_TAG.finditer(line):
        lyric += line[last:m.start()]
        last = m.end()
        if chords and len(chords) >= len(lyric):
            lyric += " " * (len(chords) + 1 - len(lyric))
        chords = chords.ljust(len(lyric)) + m.group(1)
    lyric += line[last:]
    return [x for x in (chords.rstrip(), lyric.rstrip()) if x.strip()]


@traceable(run_type="tool", name="Assemble sheet + guardrail (code)")
def assemble(song, models, placed, sections):
    """ChordPro + plain-text sheet from placed chords and section labels, then the guardrail."""
    label_at = {s["first_line"]: s["label"] for s in sections}
    out = [f"{{title: {song['title']}}}", f"{{artist: {song['artist']}}}"]
    done = set()
    for b in placed["body"]:
        if b["line"] in label_at and b["line"] not in done:
            out.append(f"{{comment: {label_at[b['line']]}}}")
            done.add(b["line"])
        out.append(b["text"])
    chordpro = "\n".join(out)

    # Chord apps reject 'Ab*', so the .cho file lists the flagged chords in a comment instead.
    flagged = ", ".join(f"{c['chord']} at {_mmss(c['time'])}" for c in placed["review"])
    cho = "\n".join([out[0], out[1], *([f"{{comment: AI unsure, please check: {flagged}}}"] if flagged else []),
                     *(l if l.startswith("{") else l.replace("*]", "]") for l in out[2:])])
    txt = [song["title"], f"by {song['artist']}"]
    for l in out[2:]:
        if m := re.match(r"^\{comment: (.*)\}$", l):
            txt += ["", f"[{m.group(1)}]"]
        else:
            txt += chords_over(l)
    if flagged:
        txt += ["", f"* = AI unsure, please check: {flagged}"]
    txt += ["", f"AI draft ({models['chords']}; {models['lyrics']}), not yet reviewed by a freelancer."]
    filename = re.sub(r"\s+", "_", re.sub(r"[^\w\- ]+", "", f"{song['title']} - {song['artist']}", flags=re.ASCII).strip()) \
        or "chord_sheet"

    # Guardrail: chords and lyrics in the sheet must be exactly what the models produced.
    sheet = " ".join(l for l in out if not l.startswith("{"))
    written = [c.replace("*", "") for c in CHORD_TAG.findall(sheet)]
    words = CHORD_TAG.sub(" ", sheet).split()
    same_chords = written == placed["expected_chords"]
    same_words = words == [x for w in placed["expected_words"] for x in w.split()]
    return {"chordpro": chordpro, "cho": cho, "txt": "\n".join(txt), "filename": filename,
            "guardrail": {"chords_match_model": same_chords, "lyrics_match_model": same_words,
                          "chords": len(written), "expected": len(placed["expected_chords"])},
            "needs_review": bool(placed["review"]) or not same_chords or not same_words}


def sheet_summary(sheet):
    return {k: sheet[k] for k in ("guardrail", "needs_review", "sections", "llm", "prompt")}


@traceable(run_type="chain", name="Draft sheet", process_outputs=sheet_summary)
def draft_sheet(result):
    """The whole step: placed chords + LLM section labels -> sheet files + guardrail."""
    placed = place_chords(result)
    system, human, prompt = section_prompt()
    sections, llm = label_sections(result["song"]["title"], placed["lyric_lines"], system, human)
    sheet = assemble(result["song"], result["models"], placed, sections)
    return {**sheet, "review": placed["review"], "sections": sections, "llm": llm, "prompt": prompt,
            "layout": placed["layout"], "chords": placed["chords"]}


if __name__ == "__main__":
    # Add the "sheet" block to a saved pipeline run (e.g. the n8n sample), without re-running the audio models:
    #   .venv/bin/python pipeline/sheet.py run.json [-o out.json]      (needs OPENAI_API_KEY in .env)
    import argparse
    from pathlib import Path

    from dotenv import load_dotenv

    load_dotenv(Path(__file__).resolve().parents[1] / ".env")
    ap = argparse.ArgumentParser()
    ap.add_argument("run")
    ap.add_argument("-o", "--out")
    a = ap.parse_args()
    result = json.loads(Path(a.run).read_text())
    result["sheet"] = draft_sheet(result)
    if not result["sheet"]["llm"]["output_valid"]:
        raise SystemExit(f"LLM step failed: {result['sheet']['llm'].get('error', 'unparseable output')}")
    text = json.dumps(result, indent=2, ensure_ascii=False)
    Path(a.out).write_text(text) if a.out else print(text)
