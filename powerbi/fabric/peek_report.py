# ==== Peek: structure of bookmarks and the AI visual in the saved report ====
import base64, json
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"
RID = "87521205-6dfc-42ee-a124-d515f8ad00a6"
KNOWN = {"textbox", "card", "lineChart", "clusteredColumnChart", "clusteredBarChart", "scatterChart",
         "tableEx", "pivotTable", "slicer", "pageNavigator", "actionButton"}
client = fabric.FabricRestClient()
parts = client.post(f"/v1/workspaces/{WS}/reports/{RID}/getDefinition?format=PBIR", lro_wait=True).json()["definition"]["parts"]
def short(o, n=600):
    return json.dumps(o, separators=(",", ":"))[:n]
for p in parts:
    try:
        js = json.loads(base64.b64decode(p["payload"]).decode("utf-8"))
    except Exception:
        continue
    path = p["path"]
    if path.endswith("bookmarks.json"):
        print("##", path, short(js, 800))
    elif path.endswith(".bookmark.json"):
        es = js.get("explorationState", {})
        print("##", path, "| keys:", list(js), "| schema:", js.get("$schema", "")[-40:])
        print("   displayName:", js.get("displayName"), "| options:", short(js.get("options"), 300))
        print("   es keys:", list(es), "| version:", es.get("version"), "| active:", es.get("activeSection"))
        for sname, sec in es.get("sections", {}).items():
            print("   section", sname, "keys:", list(sec))
            for vname, vc in sec.get("visualContainers", {}).items():
                sv = vc.get("singleVisual", {})
                if "display" in sv or vname == list(sec.get("visualContainers"))[0]:
                    print("     vc", vname, "keys:", list(vc), "| sv keys:", list(sv), "| display:", sv.get("display"))
    elif path.endswith("visual.json"):
        vt = js.get("visual", {}).get("visualType")
        if vt not in KNOWN or js.get("isHidden"):
            print("##", path, "| isHidden:", js.get("isHidden"))
            print(short(js.get("visual"), 1800))
