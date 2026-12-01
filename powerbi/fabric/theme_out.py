# ==== Print the base theme file (compressed) so it can be copied into the Desktop project ====
import base64, json, zlib
import sempy.fabric as fabric
WS = "b7709c16-4b54-4a2a-adb6-62a082925fca"; RID = "87521205-6dfc-42ee-a124-d515f8ad00a6"
parts = fabric.FabricRestClient().post(f"/v1/workspaces/{WS}/reports/{RID}/getDefinition?format=PBIR", lro_wait=True).json()["definition"]["parts"]
p = next(p for p in parts if p["path"].startswith("StaticResources/SharedResources/BaseThemes/"))
raw = base64.b64decode(p["payload"])
print(p["path"], len(raw))
print("BEGIN" + base64.b64encode(zlib.compress(raw, 9)).decode() + "END")
