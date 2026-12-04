"""Upload poc/poc_workflow.json to the chords-poc workflow on n8n, keeping live credentials.

Reads the live workflow first and copies each node's `credentials` (chosen in the
n8n UI) onto the matching node by name, so an upload never wipes them.
Needs N8N_API_URL and N8N_API_KEY in .env.

    .venv/bin/python poc/upload_workflow.py
"""

import json
import os
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
WORKFLOW_ID = "kZy8Bjjq9L8rtjau"

for line in (HERE.parent / ".env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())
URL = f"{os.environ['N8N_API_URL']}/api/v1/workflows/{WORKFLOW_ID}"
HEADERS = {"X-N8N-API-KEY": os.environ["N8N_API_KEY"], "Content-Type": "application/json"}


def call(method, body=None):
    req = urllib.request.Request(URL, method=method, headers=HEADERS,
                                 data=json.dumps(body).encode() if body else None)
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


live = call("GET")
creds = {n["name"]: n["credentials"] for n in live["nodes"] if n.get("credentials")}
wf = json.loads((HERE / "poc_workflow.json").read_text())
for n in wf["nodes"]:
    if n["name"] in creds:
        n["credentials"] = creds[n["name"]]
out = call("PUT", {k: wf[k] for k in ("name", "nodes", "connections", "settings")})
print(f"uploaded {len(out['nodes'])} nodes; kept credentials on: {sorted(creds) or 'none'}; "
      f"live version was from {live['updatedAt']}")
