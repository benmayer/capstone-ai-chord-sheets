"""Build poc/workflow.json (n8n) from the parts below; a real pipeline run is embedded as a sample.

    .venv/bin/python poc/build_workflow.py

Flow: form (freelancer submits a song) -> pipeline service (chords + lyrics + confidence)
      -> flag low-confidence chords -> LLM lays chords over lyrics -> guardrail check
      -> review page (flagged chords highlighted) or ready-to-publish page.
"""

import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "samples/pipeline_output_hila.json"
SERVICE_URL = "https://YOUR-PIPELINE-SERVICE/transcribe"   # set when the FastAPI service is deployed
# LLM for the layout step. "openai" uses the credential already on the course n8n instance;
# "anthropic" is ready for when an Anthropic credential is added there.
PROVIDER = "openai"
OPENAI = {"model": "gpt-5.4-mini", "credential": {"id": "CrMmACxPUg2qsc1F", "name": "Ben's OpenAi"}}
CLAUDE_MODEL = "claude-opus-5-5"   # Sonnet 5.5 / Haiku 5.5 are cheaper options (see cost_estimation/)
LLM_NODE = "Lay chords over lyrics (LLM)"
SAMPLE_OPTION = "Sample run (HILA - Give Me The Same)"


def node(name, type_, version, pos, params, **extra):
    return {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name, "type": type_,
            "typeVersion": version, "position": pos, "parameters": params, **extra}


def sticky(name, pos, w, h, text, color=7):
    return node(name, "n8n-nodes-base.stickyNote", 1, pos,
                {"content": text, "width": w, "height": h, "color": color})


FLAG_JS = r"""
// Keep what the LLM needs, and list the chords the AI is unsure about.
const r = $json;
const chords = r.chords.filter(c => c.chord !== 'N.C.');
const review = chords.filter(c => c.needs_review)
  .map(c => ({ time: c.start, chord: c.chord, confidence: c.confidence }));
return [{ json: {
  song: r.song, models: r.models, stats: r.stats, review,
  payload: {
    chords: chords.map(c => ({ t: c.start, chord: c.chord, check: c.needs_review })),
    lines: r.lines.map(l => ({ t: l.start, end: l.end, text: l.text })),
  },
}}];
"""

SYSTEM_PROMPT = (
    "You turn timed chords and timed lyric lines into a guitar chord sheet in ChordPro format.\n"
    "Rules:\n"
    "1. Use only the chords given, in the given order. Never add, drop, change or simplify a chord.\n"
    "2. Put each chord inline as [Chord] right before the word being sung when it starts (use the times).\n"
    "3. Chords between lyric lines go on their own line, e.g. [Am] [F] [C] [G].\n"
    "4. If a chord has check=true write it as [Chord*] so the reviewer sees it.\n"
    "5. Do not change the lyrics. Add section labels ({comment: Verse 1}, {comment: Chorus}) where the structure repeats.\n"
    "6. Start with {title: ...} and {artist: ...}. Output only the ChordPro text."
)

CHECK_JS = r"""
// Guardrail: the LLM may only format, never invent. Compare its chords with the model's.
const prev = $('Flag low-confidence chords').first().json;
// OpenAI: choices[0].message.content; Anthropic: first text block in content[]
const text = $json.choices?.[0]?.message?.content
  ?? ($json.content || []).find(c => c.type === 'text')?.text ?? '';
const expected = prev.payload.chords.map(c => c.chord);
const written = [...text.matchAll(/\[([^\]]+)\]/g)].map(m => m[1].replace('*', '').trim());
const sameChords = JSON.stringify(expected) === JSON.stringify(written);
const usage = $json.usage || {};
const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
const html = esc(text).replace(/\[([^\]]+)\]/g, (m, c) => c.endsWith('*')
  ? `<b style="color:#c0392b">[${c}]</b>` : `<b>[${c}]</b>`);
return [{ json: {
  ...prev, chordpro: text, html,
  guardrail: { same_chords_as_model: sameChords, expected: expected.length, written: written.length },
  needs_review: prev.review.length > 0 || !sameChords,
  llm: { model: $json.model, input_tokens: usage.input_tokens ?? usage.prompt_tokens,
         output_tokens: usage.output_tokens ?? usage.completion_tokens },
}}];
"""


def llm_node():
    user = "JSON.stringify({ title: $json.song.title, artist: $json.song.artist, ...$json.payload })"
    common = {"method": "POST", "authentication": "predefinedCredentialType",
              "sendBody": True, "specifyBody": "json", "options": {"timeout": 120000}}
    if PROVIDER == "openai":
        body = ("={{ JSON.stringify({ model: '" + OPENAI["model"] + "', max_completion_tokens: 16000, "
                "messages: [{ role: 'system', content: " + json.dumps(SYSTEM_PROMPT) + " }, "
                "{ role: 'user', content: " + user + " }] }) }}")
        return node(LLM_NODE, "n8n-nodes-base.httpRequest", 4.2, [940, 300], {
            **common, "url": "https://api.openai.com/v1/chat/completions",
            "nodeCredentialType": "openAiApi", "jsonBody": body},
            credentials={"openAiApi": OPENAI["credential"]})
    body = ("={{ JSON.stringify({ model: '" + CLAUDE_MODEL + "', max_tokens: 16000, "
            "output_config: { effort: 'medium' }, fallbacks: 'default', system: " + json.dumps(SYSTEM_PROMPT)
            + ", messages: [{ role: 'user', content: " + user + " }] }) }}")
    return node(LLM_NODE, "n8n-nodes-base.httpRequest", 4.2, [940, 300], {
        **common, "url": "https://api.anthropic.com/v1/messages", "nodeCredentialType": "anthropicApi",
        "sendHeaders": True,
        "headerParameters": {"parameters": [
            {"name": "anthropic-version", "value": "2023-06-01"},
            # Server-side fallback: if the model declines, the API retries on a fallback model in the same call.
            {"name": "anthropic-beta", "value": "server-side-fallback-2026-07-01"}]},
        "jsonBody": body})


def page(title, intro):
    return ("={{ `<html><body style=\"font-family:system-ui;max-width:780px;margin:2rem auto\">"
            f"<h2>{title}</h2><p>{intro}</p>"
            "<p><b>${$json.song.title}</b> by ${$json.song.artist} · "
            "${$json.stats.chords} chords · ${$json.review.length} flagged (confidence &lt; ${$json.stats.low_confidence_threshold}) · "
            "mean confidence ${$json.stats.mean_confidence} · "
            "guardrail: ${$json.guardrail.same_chords_as_model ? 'chords match the model ✔' : 'chords changed by the LLM ✘'}</p>"
            "<pre style=\"background:#f6f6f6;padding:1rem;white-space:pre-wrap\">${$json.html}</pre>"
            "<p style=\"color:#666\">Models: ${$json.models.separation} → ${$json.models.lyrics} → ${$json.models.chords} → "
            "${$json.llm.model} (${$json.llm.input_tokens} in / ${$json.llm.output_tokens} out tokens)</p>"
            "</body></html>` }}")


nodes = [
    node("Song submitted", "n8n-nodes-base.formTrigger", 2.2, [0, 300], {
        "formTitle": "Draft a chord sheet",
        "formDescription": "Content team: submit a song from the licensed catalogue. The AI drafts the chord sheet; a freelancer reviews it.",
        "formFields": {"values": [
            {"fieldLabel": "Title", "requiredField": True},
            {"fieldLabel": "Artist", "requiredField": True},
            {"fieldLabel": "Audio URL", "placeholder": "https://catalogue.example/audio/123.mp3", "requiredField": True},
            {"fieldLabel": "Source", "fieldType": "dropdown", "requiredField": True,
             "fieldOptions": {"values": [{"option": SAMPLE_OPTION}, {"option": "Live pipeline service"}]}},
        ]},
        "options": {},
    }, webhookId=str(uuid.uuid5(uuid.NAMESPACE_DNS, "chords-poc-form"))),
    node("Live service?", "n8n-nodes-base.if", 2.2, [220, 300], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{"id": "live", "leftValue": "={{ $json.Source }}", "rightValue": "Live pipeline service",
                            "operator": {"type": "string", "operation": "equals"}}],
            "combinator": "and"},
        "options": {},
    }),
    node("Sample pipeline run", "n8n-nodes-base.code", 2, [460, 420], {
        "jsCode": "// Real output of pipeline/transcribe.py on JamendoLyrics 'HILA - Give Me The Same' (CC BY-ND).\n"
                  "// Replayed so the POC runs before the Python service is deployed.\n"
                  "return [{ json: " + json.dumps(json.loads(SAMPLE.read_text()), ensure_ascii=False) + " }];"}),
    node("Analyse audio (pipeline service)", "n8n-nodes-base.httpRequest", 4.2, [460, 200], {
        "method": "POST", "url": SERVICE_URL, "sendBody": True, "specifyBody": "json",
        "jsonBody": "={{ { audio_url: $json['Audio URL'], title: $json.Title, artist: $json.Artist } }}",
        "options": {"timeout": 600000},
    }),
    node("Flag low-confidence chords", "n8n-nodes-base.code", 2, [700, 300], {"jsCode": FLAG_JS.strip()}),
    llm_node(),
    node("Guardrail check", "n8n-nodes-base.code", 2, [1180, 300], {"jsCode": CHECK_JS.strip()}),
    node("Needs freelancer review?", "n8n-nodes-base.if", 2.2, [1420, 300], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{"id": "needs-review", "leftValue": "={{ $json.needs_review }}", "rightValue": True,
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {},
    }),
    node("Review page", "n8n-nodes-base.form", 1, [1660, 200], {
        "operation": "completion", "respondWith": "showText",
        "responseText": page("Draft ready for review",
                             "Check the chords in <b style='color:#c0392b'>red*</b>: the AI is less than sure about them."),
    }),
    node("Ready to publish page", "n8n-nodes-base.form", 1, [1660, 420], {
        "operation": "completion", "respondWith": "showText",
        "responseText": page("Draft ready to publish", "No chords flagged. A spot check is still recommended."),
    }),
    sticky("Note: what this POC shows", [-60, -40], 520, 260,
           "## AI-drafted chord sheets (use case 1)\n"
           "A song goes in; a draft chord sheet comes out, with every unsure chord flagged for the freelancer.\n\n"
           "**Transparency for Chleo:** each chord carries the model's confidence; the guardrail proves the LLM "
           "only formatted and didn't invent chords; the page lists every model used and the token cost.", 4),
    sticky("Note: sample run", [400, 580], 460, 200,
           "### Sample run\nThe pipeline service (Demucs → Whisper → BTC) runs in Python, outside n8n. "
           "Until it is deployed, pick *Sample run* in the form: this node replays a **real** run on "
           "*HILA – Give Me The Same* (JamendoLyrics, CC BY-ND).", 6),
    sticky("Note: guardrail", [1120, 580], 420, 180,
           "### Guardrail\nCompares the chords in the LLM's sheet with the chord model's output. "
           "Any difference sends the sheet to review, so the LLM can't silently change the music.", 5),
]

C = lambda a, b, i=0: {a: {"main": [[{"node": b, "type": "main", "index": 0}]]}}
connections = {}
for a, b in [("Song submitted", "Live service?"),
             ("Analyse audio (pipeline service)", "Flag low-confidence chords"),
             ("Sample pipeline run", "Flag low-confidence chords"),
             ("Flag low-confidence chords", LLM_NODE),
             (LLM_NODE, "Guardrail check"),
             ("Guardrail check", "Needs freelancer review?")]:
    connections.update(C(a, b))
connections["Live service?"] = {"main": [
    [{"node": "Analyse audio (pipeline service)", "type": "main", "index": 0}],
    [{"node": "Sample pipeline run", "type": "main", "index": 0}]]}
connections["Needs freelancer review?"] = {"main": [
    [{"node": "Review page", "type": "main", "index": 0}],
    [{"node": "Ready to publish page", "type": "main", "index": 0}]]}

workflow = {
    "name": "chords-poc",
    "nodes": nodes,
    "connections": connections,
    "settings": {"executionOrder": "v1"},
}
(HERE / "workflow.json").write_text(json.dumps(workflow, indent=2, ensure_ascii=False))
print("wrote poc/workflow.json:", len(nodes), "nodes")
