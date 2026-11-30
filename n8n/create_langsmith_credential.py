"""Create the n8n credential that lets the workflow write to LangSmith (header x-api-key, EU host only).

Reads LANGSMITH_API_KEY from .env and sends it to your own n8n instance; prints only the new credential id.
Put that id into LANGSMITH_CREDENTIAL in build_workflow.py.

    .venv/bin/python n8n/create_langsmith_credential.py
"""

import json
import os
import urllib.request
from pathlib import Path

for line in (Path(__file__).resolve().parents[1] / ".env").read_text().splitlines():
    if "=" in line and not line.startswith("#"):
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

body = {"name": "LangSmith (EU, header x-api-key)", "type": "httpHeaderAuth",
        "data": {"name": "x-api-key", "value": os.environ["LANGSMITH_API_KEY"],
                 "allowedHttpRequestDomains": "domains", "allowedDomains": "eu.api.smith.langchain.com"}}
req = urllib.request.Request(f"{os.environ['N8N_API_URL']}/api/v1/credentials", method="POST",
                             headers={"X-N8N-API-KEY": os.environ["N8N_API_KEY"], "Content-Type": "application/json"},
                             data=json.dumps(body).encode())
with urllib.request.urlopen(req, timeout=30) as r:
    out = json.load(r)
print("created credential:", out["id"], out["name"])
