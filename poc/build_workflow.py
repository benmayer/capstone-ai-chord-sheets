"""Build poc/workflow.json (n8n) from the parts below; a real pipeline run is embedded as a sample.

    .venv/bin/python poc/build_workflow.py

Flow: form (content team submits a song) -> pipeline service (chords + lyrics + confidence)
      -> place chords on words (code, by timestamp) -> LLM labels sections (verse, chorus)
      -> assemble sheet + guardrail -> review page (flagged chords highlighted) or ready page.

Principle (plan/decisions.md, D1): the AI that hears the music is never overruled by the AI
that writes the text. The LLM never sees or writes a chord.
"""

import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "samples/pipeline_output_hila.json"
SERVICE_URL = "https://ben-lukas-mayer--chord-sheets-pipeline-pipeline-analyse.eu-west.modal.run"   # JSON: audio_url
UPLOAD_URL = "https://ben-lukas-mayer--chord-sheets-pipeline-pipeline-upload.eu-west.modal.run"    # multipart: file   # Modal endpoint printed by service/modal.sh deploy (service/modal_app.py)
SERVICE_CREDENTIAL = {"id": "UCvzQWFyrqJhPyPY", "name": "Modal pipeline (proxy token)"}   # header auth, *.modal.run only
# LLM for the layout step. "openai" uses the credential already on the course n8n instance;
# "anthropic" is ready for when an Anthropic credential is added there.
PROVIDER = "openai"
OPENAI = {"model": "gpt-5.4-mini", "credential": {"id": "CrMmACxPUg2qsc1F", "name": "Ben's OpenAi"}}
CLAUDE_MODEL = "claude-opus-5-5"   # Sonnet 5.5 / Haiku 5.5 are cheaper options (see cost_estimation/)
LLM_NODE = "Label sections (LLM)"
SAMPLE_OPTION = "Sample run (HILA - Give Me The Same)"


def node(name, type_, version, pos, params, **extra):
    return {"id": str(uuid.uuid5(uuid.NAMESPACE_DNS, name)), "name": name, "type": type_,
            "typeVersion": version, "position": pos, "parameters": params, **extra}


def sticky(name, pos, w, h, text, color=7):
    return node(name, "n8n-nodes-base.stickyNote", 1, pos,
                {"content": text, "width": w, "height": h, "color": color})


PREPARE_UPLOAD_JS = r"""
// The form stores the upload under a key derived from the field name; give it a fixed one for the HTTP node.
const item = $input.first();
const key = Object.keys(item.binary || {})[0];
return [{ json: item.json, binary: { audio: item.binary[key] } }];
"""

PLACE_JS = r"""
// Deterministic chord placement: each chord goes before the word being sung when it starts.
// Uses the chord model's and Whisper's timestamps only; no LLM involved.
const r = $json;
const EARLY = 0.25;                       // a chord may land up to 0.25 s before its word
const chords = r.chords.filter(c => c.chord !== 'N.C.');
const review = chords.filter(c => c.needs_review)
  .map(c => ({ time: c.start, chord: c.chord, confidence: c.confidence }));
const tag = c => `[${c.chord}${c.needs_review ? '*' : ''}]`;
// Each word belongs to exactly one line: the last line that starts at or before it.
const lines = r.lines.map(l => ({ ...l, words: [] }));
for (const w of r.words) {
  let li = 0;
  while (li + 1 < lines.length && lines[li + 1].start <= w.start + 0.01) li++;
  lines[li].words.push(w);
}
const onWord = lines.map(() => ({}));     // onWord[line][wordIndex] = [chord tags]
const trailing = lines.map(() => []);     // chords after the last word of a line
const between = lines.map(() => []);      // instrumental chords before line i
between.push([]);                         // ... and after the last line (outro)
for (const c of chords) {
  const li = lines.findIndex(l => c.start >= l.start - EARLY && c.start < l.end);
  if (li < 0) {
    const next = lines.findIndex(l => l.start > c.start);
    between[next < 0 ? lines.length : next].push(tag(c));
    continue;
  }
  const wi = lines[li].words.findIndex(w => w.start >= c.start - EARLY);
  if (wi < 0) trailing[li].push(tag(c)); else (onWord[li][wi] ||= []).push(tag(c));
}
const body = [];
lines.forEach((l, i) => {
  if (between[i].length) body.push({ kind: 'instrumental', line: i, text: between[i].join(' ') });
  const sung = l.words.length
    ? l.words.map((w, wi) => (onWord[i][wi] || []).join('') + w.word).join(' ')
    : l.text;
  body.push({ kind: 'lyric', line: i, text: [sung, ...trailing[i]].join(' ') });
});
if (between[lines.length].length)
  body.push({ kind: 'instrumental', line: lines.length, text: between[lines.length].join(' ') });
return [{ json: {
  song: r.song, models: r.models, stats: r.stats, service: r.service || null, review, body,
  expected_chords: chords.map(c => c.chord),
  expected_words: r.words.map(w => w.word),
  lyric_lines: lines.map((l, i) => ({ n: i, text: l.text })),   // all the LLM gets to see
}}];
"""

SYSTEM_PROMPT = (
    "You label the sections of a song from its numbered lyric lines.\n"
    "Return JSON only, in this shape: {\"sections\": [{\"label\": \"Verse 1\", \"first_line\": 0}, ...]}\n"
    "- Labels: Intro, Verse 1, Verse 2, ..., Pre-chorus, Chorus, Bridge, Outro.\n"
    "- first_line is the number of the line where the section starts, in ascending order.\n"
    "- Lines that repeat (or nearly repeat) usually belong to the chorus.\n"
    "- Return only section labels and line numbers: no lyrics, no chords."
)

ASSEMBLE_JS = r"""
// Assemble the ChordPro sheet: placed chords (code) + section labels (LLM), then the guardrail.
const prev = $('Place chords on words').first().json;
// OpenAI: choices[0].message.content; Anthropic: first text block in content[]
const text = $json.choices?.[0]?.message?.content
  ?? ($json.content || []).find(c => c.type === 'text')?.text ?? '';
let sections = [], llmOk = true;
try { sections = JSON.parse(text.slice(text.indexOf('{'), text.lastIndexOf('}') + 1)).sections || []; }
catch (e) { llmOk = false; }
// Keep only well-formed labels; strip brackets/braces so a label can't smuggle in a chord.
sections = sections
  .filter(s => typeof s.label === 'string' && Number.isInteger(s.first_line)
               && s.first_line >= 0 && s.first_line < prev.lyric_lines.length)
  .map(s => ({ label: s.label.replace(/[\[\]{}]/g, '').trim().slice(0, 30), first_line: s.first_line }));
const labelAt = Object.fromEntries(sections.map(s => [s.first_line, s.label]));
const out = [`{title: ${prev.song.title}}`, `{artist: ${prev.song.artist}}`];
const done = new Set();
for (const b of prev.body) {
  if (labelAt[b.line] !== undefined && !done.has(b.line)) { out.push(`{comment: ${labelAt[b.line]}}`); done.add(b.line); }
  out.push(b.text);
}
const chordpro = out.join('\n');

// Downloads. Chord apps reject 'Ab*', so the .cho file lists the flagged chords in a comment instead.
const mmss = t => `${Math.floor(t / 60)}:${String(Math.round(t % 60)).padStart(2, '0')}`;
const flagged = prev.review.map(c => `${c.chord} at ${mmss(c.time)}`).join(', ');
const cho = [out[0], out[1], ...(flagged ? [`{comment: AI unsure, please check: ${flagged}}`] : []),
  ...out.slice(2).map(l => l.startsWith('{') ? l : l.replace(/\*\]/g, ']'))].join('\n');
// Plain text: chords above the lyrics, the classic chord-sheet layout, readable in any editor.
function chordsOver(line) {
  let lyric = '', chords = '', last = 0, m;
  const re = /\[([^\]]+)\]/g;
  while ((m = re.exec(line))) {
    lyric += line.slice(last, m.index); last = re.lastIndex;
    if (chords.length && chords.length >= lyric.length) lyric += ' '.repeat(chords.length + 1 - lyric.length);
    chords = chords.padEnd(lyric.length) + m[1];
  }
  lyric += line.slice(last);
  return [chords.trimEnd(), lyric.trimEnd()].filter(x => x.trim());
}
const txtLines = [prev.song.title, `by ${prev.song.artist}`];
for (const l of out.slice(2)) {
  const c = l.match(/^\{comment: (.*)\}$/);
  if (c) { txtLines.push('', `[${c[1]}]`); continue; }
  txtLines.push(...chordsOver(l));
}
if (flagged) txtLines.push('', `* = AI unsure, please check: ${flagged}`);
txtLines.push('', `AI draft (${prev.models.chords}; ${prev.models.lyrics}), not yet reviewed by a freelancer.`);
const txt = txtLines.join('\n');
const filename = `${prev.song.title} - ${prev.song.artist}`.replace(/[^\w\- ]+/g, '').trim().replace(/\s+/g, '_') || 'chord_sheet';
const dataUri = (mime, text) => `data:${mime};charset=utf-8,${encodeURIComponent(text)}`;

// Guardrail: chords and lyrics in the sheet must be exactly what the models produced.
const sheet = out.filter(l => !l.startsWith('{')).join(' ');
const written = [...sheet.matchAll(/\[([^\]]+)\]/g)].map(m => m[1].replace('*', ''));
const words = sheet.replace(/\[[^\]]+\]/g, ' ').split(/\s+/).filter(Boolean);
const sameChords = JSON.stringify(written) === JSON.stringify(prev.expected_chords);
const sameWords = JSON.stringify(words) === JSON.stringify(prev.expected_words.flatMap(w => w.split(/\s+/)).filter(Boolean));

const esc = s => s.replace(/&/g, '&amp;').replace(/</g, '&lt;');
const html = esc(chordpro)
  .replace(/^\{comment: (.*)\}$/gm, '<i style="color:#888">$1</i>')
  .replace(/\[([^\]]+)\]/g, (m, c) => c.endsWith('*') ? `<b style="color:#c0392b">[${c}]</b>` : `<b>[${c}]</b>`);
const usage = $json.usage || {};
return [{ json: {
  song: prev.song, models: prev.models, stats: prev.stats, service: prev.service, review: prev.review, chordpro, html,
  txt, cho, filename, txt_href: dataUri('text/plain', txt), cho_href: dataUri('application/octet-stream', cho),
  sections: sections.length, llm_output_valid: llmOk,
  guardrail: { chords_match_model: sameChords, lyrics_match_model: sameWords,
               chords: written.length, expected: prev.expected_chords.length },
  needs_review: prev.review.length > 0 || !sameChords || !sameWords,
  llm: { model: $json.model, input_tokens: usage.input_tokens ?? usage.prompt_tokens,
         output_tokens: usage.output_tokens ?? usage.completion_tokens },
}}];
"""


def llm_node():
    user = "JSON.stringify({ title: $json.song.title, lines: $json.lyric_lines })"
    common = {"method": "POST", "authentication": "predefinedCredentialType",
              "sendBody": True, "specifyBody": "json", "options": {"timeout": 120000}}
    if PROVIDER == "openai":
        body = ("={{ JSON.stringify({ model: '" + OPENAI["model"] + "', max_completion_tokens: 16000, "
                "response_format: { type: 'json_object' }, messages: [{ role: 'system', content: " + json.dumps(SYSTEM_PROMPT) + " }, "
                "{ role: 'user', content: " + user + " }] }) }}")
        return node(LLM_NODE, "n8n-nodes-base.httpRequest", 4.2, [1360, 300], {
            **common, "url": "https://api.openai.com/v1/chat/completions",
            "nodeCredentialType": "openAiApi", "jsonBody": body},
            credentials={"openAiApi": OPENAI["credential"]})
    body = ("={{ JSON.stringify({ model: '" + CLAUDE_MODEL + "', max_tokens: 16000, "
            "output_config: { effort: 'medium' }, fallbacks: 'default', system: " + json.dumps(SYSTEM_PROMPT)
            + ", messages: [{ role: 'user', content: " + user + " }] }) }}")
    return node(LLM_NODE, "n8n-nodes-base.httpRequest", 4.2, [1360, 300], {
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
            "guardrail: ${$json.guardrail.chords_match_model && $json.guardrail.lyrics_match_model ? 'chords and lyrics exactly as the models heard them ✔' : 'sheet differs from the models ✘'}</p>"
            "<p><a download=\"${$json.filename}.txt\" href=\"${$json.txt_href}\">⬇ Download .txt</a> (chords above lyrics, opens anywhere) · "
            "<a download=\"${$json.filename}.cho\" href=\"${$json.cho_href}\">⬇ Download .cho</a> (ChordPro, for chord apps)</p>"
            "<pre style=\"background:#f6f6f6;padding:1rem;white-space:pre-wrap\">${$json.html}</pre>"
            "<p style=\"color:#666\">Models: ${$json.models.separation} → ${$json.models.lyrics} → ${$json.models.chords} → "
            "${$json.llm.model}, section labels only (${$json.sections} sections; ${$json.llm.input_tokens} in / ${$json.llm.output_tokens} out tokens)<br>"
            "Analysed: ${$json.service ? `live on ${$json.service.host} (${$json.service.gpu} GPU) in ${$json.service.total_s} s${$json.service.cold_start ? ', cold start' : ''}` : 'sample run (replayed laptop output)'}</p>"
            "</body></html>` }}")


nodes = [
    node("Song submitted", "n8n-nodes-base.formTrigger", 2.2, [0, 300], {
        "formTitle": "Draft a chord sheet",
        "formDescription": "Content team: upload a song from the licensed catalogue (or paste a link to it). The AI drafts the chord sheet; a freelancer reviews it. Only upload audio you have the rights to.",
        "formFields": {"values": [
            {"fieldLabel": "Title", "requiredField": True},
            {"fieldLabel": "Artist", "requiredField": True},
            {"fieldLabel": "Audio file", "fieldType": "file", "multipleFiles": False,
             "acceptFileTypes": ".mp3, .wav, .m4a, .flac, .ogg", "requiredField": False},
            {"fieldLabel": "Audio URL", "placeholder": "…or an https link, e.g. https://raw.githubusercontent.com/f90/jamendolyrics/master/mp3/HILA_-_Give_Me_the_Same.mp3", "requiredField": False},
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
    node("Sample pipeline run", "n8n-nodes-base.code", 2, [880, 440], {
        "jsCode": "// Real output of pipeline/transcribe.py on JamendoLyrics 'HILA - Give Me The Same' (CC BY-ND).\n"
                  "// Replayed so the demo works without the Modal service (e.g. offline, or to save a cold start).\n"
                  "return [{ json: " + json.dumps(json.loads(SAMPLE.read_text()), ensure_ascii=False) + " }];"}),
    node("File uploaded?", "n8n-nodes-base.if", 2.2, [440, 140], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "loose", "version": 2},
            "conditions": [{"id": "has-file", "leftValue": "={{ Object.keys($binary || {}).length > 0 }}", "rightValue": True,
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {},
    }),
    node("Prepare upload", "n8n-nodes-base.code", 2, [660, 40], {"jsCode": PREPARE_UPLOAD_JS.strip()}),
    node("Analyse uploaded audio (pipeline service)", "n8n-nodes-base.httpRequest", 4.2, [880, 40], {
        "method": "POST", "url": UPLOAD_URL,
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendBody": True, "contentType": "multipart-form-data",
        "bodyParameters": {"parameters": [
            {"parameterType": "formBinaryData", "name": "file", "inputDataFieldName": "audio"},
            {"name": "title", "value": "={{ $json.Title }}"},
            {"name": "artist", "value": "={{ $json.Artist }}"}]},
        "options": {"timeout": 600000, "redirect": {"redirect": {"followRedirects": True, "maxRedirects": 10}}},
    }, credentials={"httpHeaderAuth": SERVICE_CREDENTIAL}),
    node("Analyse audio (pipeline service)", "n8n-nodes-base.httpRequest", 4.2, [880, 220], {
        "method": "POST", "url": SERVICE_URL,
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "={{ { audio_url: $json['Audio URL'], title: $json.Title, artist: $json.Artist } }}",
        # Cold start + a 4-min song can pass Modal's 150 s web limit; Modal then redirects (303) to the result.
        "options": {"timeout": 600000, "redirect": {"redirect": {"followRedirects": True, "maxRedirects": 10}}},
    }, credentials={"httpHeaderAuth": SERVICE_CREDENTIAL}),
    node("Place chords on words", "n8n-nodes-base.code", 2, [1120, 300], {"jsCode": PLACE_JS.strip()}),
    llm_node(),
    node("Assemble sheet + guardrail", "n8n-nodes-base.code", 2, [1600, 300], {"jsCode": ASSEMBLE_JS.strip()}),
    node("Needs freelancer review?", "n8n-nodes-base.if", 2.2, [1840, 300], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{"id": "needs-review", "leftValue": "={{ $json.needs_review }}", "rightValue": True,
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {},
    }),
    node("Review page", "n8n-nodes-base.form", 1, [2080, 200], {
        "operation": "completion", "respondWith": "showText",
        "responseText": page("Draft ready for review",
                             "Check the chords in <b style='color:#c0392b'>red*</b>: the AI is less than sure about them."),
    }),
    node("Ready to publish page", "n8n-nodes-base.form", 1, [2080, 420], {
        "operation": "completion", "respondWith": "showText",
        "responseText": page("Draft ready to publish", "No chords flagged. A spot check is still recommended."),
    }),
    sticky("Note: what this POC shows", [-60, -40], 520, 260,
           "## AI-drafted chord sheets (use case 1)\n"
           "A song goes in; a draft chord sheet comes out, with every unsure chord flagged for the freelancer.\n\n"
           "**Transparency for Chleo:** each chord carries the model's confidence; chords are placed by code from "
           "the timestamps, the LLM only names the sections; the guardrail proves the sheet holds exactly what the "
           "models heard; the page lists every model used and the token cost.", 4),
    sticky("Note: sample run", [640, 620], 460, 200,
           "### Live service or sample run\nThe audio models (Demucs → Whisper → BTC) run on a **Modal** GPU "
           "(decision D2); n8n only orchestrates. *Live pipeline service* analyses the audio URL (~17 s; the first "
           "call after idle starts a container and can take minutes). *Sample run* replays a real run on "
           "*HILA – Give Me The Same* (JamendoLyrics, CC BY-ND).", 6),
    sticky("Note: guardrail", [1540, 580], 420, 180,
           "### The AI that hears the music is never overruled by the AI that writes the text\n"
           "We first let the LLM place the chords: it dropped 49 of 103 (decision D1). Now code places them; "
           "the LLM only returns section labels. The guardrail still checks chords and lyrics.", 5),
]

C = lambda a, b, i=0: {a: {"main": [[{"node": b, "type": "main", "index": 0}]]}}
connections = {}
for a, b in [("Song submitted", "Live service?"),
             ("Analyse audio (pipeline service)", "Place chords on words"),
             ("Prepare upload", "Analyse uploaded audio (pipeline service)"),
             ("Analyse uploaded audio (pipeline service)", "Place chords on words"),
             ("Sample pipeline run", "Place chords on words"),
             ("Place chords on words", LLM_NODE),
             (LLM_NODE, "Assemble sheet + guardrail"),
             ("Assemble sheet + guardrail", "Needs freelancer review?")]:
    connections.update(C(a, b))
connections["Live service?"] = {"main": [
    [{"node": "File uploaded?", "type": "main", "index": 0}],
    [{"node": "Sample pipeline run", "type": "main", "index": 0}]]}
connections["File uploaded?"] = {"main": [
    [{"node": "Prepare upload", "type": "main", "index": 0}],
    [{"node": "Analyse audio (pipeline service)", "type": "main", "index": 0}]]}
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
