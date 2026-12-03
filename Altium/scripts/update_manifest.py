"""Rebuild the public skill file manifest, excluding local secrets and caches."""
from pathlib import Path
from datetime import datetime,timezone
import hashlib,json
ROOT=Path(__file__).resolve().parent.parent

def included(path):
    rel=path.relative_to(ROOT)
    return (path.is_file() and not any(p in ("private","__pycache__",".git",".pytest_cache") for p in rel.parts)
            and path.suffix.lower() not in (".pyc",".zip") and path.name!="bundle_manifest.json"
            and not path.name.endswith("credentials.local.json"))

def main():
    files=[{"path":p.relative_to(ROOT).as_posix(),"bytes":p.stat().st_size,
            "sha256":hashlib.sha256(p.read_bytes()).hexdigest()} for p in sorted(ROOT.rglob("*")) if included(p)]
    frames=[]
    for name in ("A3_Form1.SchDot","A3_Form2A.SchDot"):
        p=ROOT/"assets/gost"/name
        assert p.read_bytes().startswith(bytes.fromhex("d0cf11e0a1b11ae1")),"Invalid native frame"
        frames.append({"file":name,"sha256":hashlib.sha256(p.read_bytes()).hexdigest()})
    manifest={"name":"altium-project-development","built_at":datetime.now(timezone.utc).isoformat(),
              "scope":"Public repository export; real credentials and account data excluded",
              "private_credentials_included":False,"optional_local_credential_file":"private/compel_credentials.local.json",
              "frames":frames,"files":files}
    (ROOT/"bundle_manifest.json").write_text(json.dumps(manifest,ensure_ascii=False,indent=2),encoding="utf-8",newline="\n")
    print(json.dumps({"status":"PASS","public_files":len(files),"credentials_included":False}))
if __name__=="__main__":main()
