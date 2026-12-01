# ==== Peek at the saved report's definition (format reference for the generator) ====
import base64, json
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"
RID = "87521205-6dfc-42ee-a124-d515f8ad00a6"
client = fabric.FabricRestClient()
resp = client.post(f"/v1/workspaces/{WS}/reports/{RID}/getDefinition?format=PBIR", lro_wait=True)
parts = resp.json()["definition"]["parts"]
for p in parts:
    body = base64.b64decode(p["payload"]).decode("utf-8", "replace")
    try:
        body = json.dumps(json.loads(body), separators=(",", ":"))
    except Exception:
        pass
    if "StaticResources" in p["path"]:
        print("##", p["path"], len(body)); continue
    print("##", p["path"]); print(body[:1500])
