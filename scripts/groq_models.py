import os, requests
r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {os.environ['GROQ_API_KEY']}"}, timeout=30)
print("HTTP", r.status_code)
for m in sorted(x["id"] for x in r.json().get("data", [])): print("MODEL", m)
