"""Build poc/poc_workflow.json (n8n) from the parts below; a real pipeline run is embedded as a sample.

    .venv/bin/python poc/build_workflow.py

Flow: form (content team submits a song) -> pipeline service on Modal (chords + lyrics + confidence,
      chords placed on words by code, sections labelled by the LLM, guardrail; see pipeline/sheet.py)
      -> format the pages -> review page (flagged chords highlighted) or ready page.

n8n orchestrates (intake, routing, delivery); all AI logic lives in the service, so n8n, the MVP and
the evaluation run the same code. Principle (plan/decisions.md, D1): the AI that hears the music is
never overruled by the AI that writes the text. The LLM never sees or writes a chord.
"""

import json
import uuid
from pathlib import Path

HERE = Path(__file__).resolve().parent
SAMPLE = HERE / "samples/pipeline_output_hila.json"
SERVICE_URL = "https://ben-lukas-mayer--chord-sheets-pipeline-pipeline-analyse.eu-west.modal.run"   # JSON: audio_url
UPLOAD_URL = "https://ben-lukas-mayer--chord-sheets-pipeline-pipeline-upload.eu-west.modal.run"    # multipart: file   # Modal endpoint printed by service/modal.sh deploy (service/modal_app.py)
SERVICE_CREDENTIAL = {"id": "UCvzQWFyrqJhPyPY", "name": "Modal pipeline (proxy token)"}   # header auth, *.modal.run only
N8N_BASE = "https://ac-ft-26-10-05.n8n.irn.hk"   # for the link from a LangSmith trace back to this n8n execution
N8N_URL_EXPR = "{{ '" + N8N_BASE + "/workflow/' + $workflow.id + '/executions/' + $execution.id }}"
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

FORMAT_JS = r"""
// Presentation only: the service already drafted the sheet and ran the guardrail (pipeline/sheet.py).
const r = $json, s = r.sheet;
const esc = t => t.replace(/&/g, '&amp;').replace(/</g, '&lt;');
const html = esc(s.chordpro)
  .replace(/^\{comment: (.*)\}$/gm, '<i style="color:#888">$1</i>')
  .replace(/\[([^\]]+)\]/g, (m, c) => c.endsWith('*') ? `<b style="color:#c0392b">[${c}]</b>` : `<b>[${c}]</b>`);
const dataUri = (mime, text) => `data:${mime};charset=utf-8,${encodeURIComponent(text)}`;
return [{ json: {
  song: r.song, models: r.models, stats: r.stats, service: r.service || null, review: s.review,
  chordpro: s.chordpro, html, trace_url: r.trace?.url || null, prompt: s.prompt, filename: s.filename,
  txt_href: dataUri('text/plain', s.txt), cho_href: dataUri('application/octet-stream', s.cho),
  sections: s.sections.length, llm_output_valid: s.llm.output_valid, llm: s.llm,
  guardrail: s.guardrail, needs_review: s.needs_review,
}}];
"""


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
            "Prompt: ${$json.prompt.name}${$json.prompt.commit ? ' @ ' + $json.prompt.commit : ''} (${$json.prompt.source})<br>"
            "LangSmith: ${$json.trace_url ? `<a href=\"${$json.trace_url}\">open the full trace</a> (audio steps + section labels)` : 'no trace (sample run)'}<br>"
            "Analysed: ${$json.service ? `live on ${$json.service.host} (${$json.service.gpu} GPU) in ${$json.service.total_s} s${$json.service.cold_start ? ', cold start' : ''}` : 'sample run (replayed laptop output)'}</p>"
            "</body></html>` }}")


# n8n's form has no loading page: after Submit the button is disabled while the page polls for the result.
# This CSS shows a message under the button during that wait (relies on n8n's #submit-btn id).
WAITING_MESSAGE = ("Analysing your song… this usually takes less than a minute. If the service hasn't been used "
                   "in a while it can take up to 20 minutes so keep this tab open until it says it's done or there's an error")
WAITING_CSS = ('form:has(#submit-btn:disabled)::after { content: "' + WAITING_MESSAGE + '"; display: block; '
               'margin-top: 16px; padding: 12px 16px; border-radius: 8px; background: #fff4e5; color: #5c3b00; '
               'font-size: 14px; line-height: 1.5; text-align: center; }')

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
        "options": {"customCss": WAITING_CSS},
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
        "jsCode": "// Real output of the pipeline service (transcribe.py + sheet.py) on JamendoLyrics 'HILA - Give Me The Same' (CC BY-ND).\n"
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
            {"name": "artist", "value": "={{ $json.Artist }}"},
            {"name": "n8n_execution_id", "value": "={{ $execution.id }}"},
            {"name": "n8n_url", "value": "=" + N8N_URL_EXPR}]},
        "options": {"timeout": 1200000, "redirect": {"redirect": {"followRedirects": True, "maxRedirects": 20}}},
    }, credentials={"httpHeaderAuth": SERVICE_CREDENTIAL}),
    node("Analyse audio (pipeline service)", "n8n-nodes-base.httpRequest", 4.2, [880, 220], {
        "method": "POST", "url": SERVICE_URL,
        "authentication": "genericCredentialType", "genericAuthType": "httpHeaderAuth",
        "sendBody": True, "specifyBody": "json",
        "jsonBody": "={{ { audio_url: $json['Audio URL'], title: $json.Title, artist: $json.Artist, "
                    "n8n_execution_id: $execution.id, n8n_url: '" + N8N_BASE + "/workflow/' + $workflow.id + '/executions/' + $execution.id } }}",
        # Cold start + a 4-min song can pass Modal's 150 s web limit; Modal then redirects (303) to the result.
        "options": {"timeout": 1200000, "redirect": {"redirect": {"followRedirects": True, "maxRedirects": 20}}},
    }, credentials={"httpHeaderAuth": SERVICE_CREDENTIAL}),
    node("Format pages", "n8n-nodes-base.code", 2, [1120, 300], {"jsCode": FORMAT_JS.strip()}),
    node("Needs freelancer review?", "n8n-nodes-base.if", 2.2, [1360, 300], {
        "conditions": {
            "options": {"caseSensitive": True, "leftValue": "", "typeValidation": "strict", "version": 2},
            "conditions": [{"id": "needs-review", "leftValue": "={{ $json.needs_review }}", "rightValue": True,
                            "operator": {"type": "boolean", "operation": "true", "singleValue": True}}],
            "combinator": "and"},
        "options": {},
    }),
    node("Review page", "n8n-nodes-base.form", 1, [1600, 200], {
        "operation": "completion", "respondWith": "showText",
        "responseText": page("Draft ready for review",
                             "Check the chords in <b style='color:#c0392b'>red*</b>: the AI is less than sure about them."),
    }),
    node("Ready to publish page", "n8n-nodes-base.form", 1, [1600, 420], {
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
           "### Live service or sample run\nThe audio models (Demucs → Whisper → BTC), chord placement and the LLM "
           "section labels run in one service on a **Modal** GPU (decision D2); n8n only orchestrates. *Live pipeline service* analyses the audio URL (~17 s; the first "
           "call after idle starts a container and can take minutes). *Sample run* replays a real run on "
           "*HILA – Give Me The Same* (JamendoLyrics, CC BY-ND).", 6),
    sticky("Note: guardrail", [1240, 580], 420, 180,
           "### The AI that hears the music is never overruled by the AI that writes the text\n"
           "We first let the LLM place the chords: it dropped 49 of 103 (decision D1). Now code places them; "
           "the LLM only returns section labels. The service's guardrail still checks chords and lyrics.", 5),
]

C = lambda a, b, i=0: {a: {"main": [[{"node": b, "type": "main", "index": 0}]]}}
connections = {}
for a, b in [("Song submitted", "Live service?"),
             ("Analyse audio (pipeline service)", "Format pages"),
             ("Prepare upload", "Analyse uploaded audio (pipeline service)"),
             ("Analyse uploaded audio (pipeline service)", "Format pages"),
             ("Sample pipeline run", "Format pages"),
             ("Format pages", "Needs freelancer review?")]:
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
(HERE / "poc_workflow.json").write_text(json.dumps(workflow, indent=2, ensure_ascii=False))
print("wrote poc/poc_workflow.json:", len(nodes), "nodes")
