"""Validate bundled files, native frame signatures, and private-data separation."""
from pathlib import Path
import hashlib,json,sys
ROOT=Path(__file__).resolve().parent.parent
def main():
    manifest=json.loads((ROOT/"bundle_manifest.json").read_text(encoding="utf-8"))
    checked=0
    for entry in manifest["files"]:
        path=(ROOT/entry["path"]).resolve()
        assert ROOT.resolve() in path.parents,"Path outside bundle"
        assert hashlib.sha256(path.read_bytes()).hexdigest()==entry["sha256"],"Changed bundled file: "+entry["path"]
        checked+=1
    for name in ("A3_Form1.SchDot","A3_Form2A.SchDot"):
        assert (ROOT/"assets/gost"/name).read_bytes().startswith(bytes.fromhex("d0cf11e0a1b11ae1")),"Invalid native frame container"
    creds=ROOT/"private/compel_credentials.local.json"
    if creds.exists():
        secret=json.loads(creds.read_text(encoding="utf-8-sig"))
        assert secret.get("email") and secret.get("password"),"Private credentials incomplete"
        for entry in manifest["files"]:
            content=(ROOT/entry["path"]).read_bytes()
            for key in ("email","password"):
                assert secret[key].encode("utf-8") not in content,"Private data leaked into "+entry["path"]
        secret.clear()
    profiles=json.loads((ROOT/"assets/settings/fabrication_profiles.json").read_text(encoding="utf-8"))
    for profile in profiles["profiles"].values():
        via=profile["via_preferred"]
        assert (via["diameter"]-via["hole"])/2+1e-9>=profile["pth_annular_ring_min"],"Preferred via violates annular ring"
        assert profile["track_width"]["min"]<=profile["track_width"]["preferred"]<=profile["track_width"]["max"]
    print(json.dumps({"status":"PASS","files_checked":checked,"native_frames":2,"manufacturing_profiles":len(profiles["profiles"]),"private_credentials_present":creds.exists(),"private_data_in_public_files":False}))
if __name__=="__main__":main()
