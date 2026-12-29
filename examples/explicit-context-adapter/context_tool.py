#!/usr/bin/env python3
# SPDX-License-Identifier: AGPL-3.0-or-later
"""Explicit, local-only OpenViking document context adapter.
No session capture, no external endpoints, no recursive file import.
"""
from __future__ import annotations
import argparse, hashlib, json, os, re, sys, time
from pathlib import Path
from datetime import datetime, timezone
ROOT=Path(__file__).resolve().parent
INBOX=ROOT/"approved-inbox"
STALE=ROOT/"context-index.json"
SCOPES={"approved":"viking://resources/approved","validation":"viking://resources/validation"}
MAX_FILE=2*1024*1024
def guard_uri(uri, scope):
    prefix=SCOPES[scope]
    if not (uri.startswith(prefix+"/") and len(uri)<800) or any(x in uri for x in ('\\','%','?','#','\x00')) or any(x in ('.','..','') for x in uri[len(prefix)+1:].split('/')):
        raise ValueError("URI outside allowed scope or invalid path")
    return uri
def eligible_file(name):
    n=Path(name)
    if n.name!=name or n.is_absolute() or name.startswith(".") or n.suffix.lower() not in (".md",".txt"):
        raise ValueError("Only an explicitly staged, single .md/.txt file is accepted")
    p=INBOX/n
    if p.is_symlink() or not p.is_file() or p.resolve().parent!=INBOX.resolve():
        raise ValueError("Missing file, non-regular file, or disallowed symlink")
    if p.stat().st_size>MAX_FILE: raise ValueError("Maximum approved file size is 2 MiB")
    b=p.read_bytes(); txt=b.decode("utf-8")
    if not txt.strip():raise ValueError("Empty file")
    # An additional guard, not a substitute for human/agent review of approved inputs.
    if re.search(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----|(?i:authorization:\s*bearer\s+[A-Za-z0-9._~+/-]{12,})|(?:sk-[A-Za-z0-9_-]{20,})",txt):
        raise ValueError("Possible credential in staged document; do not index")
    return p,b
def parse():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--validate",action="store_true",help=argparse.SUPPRESS)
    sub=parser.add_subparsers(dest="cmd",required=True)
    p=sub.add_parser("find");p.add_argument("query");p.add_argument("--scope",choices=SCOPES,default="approved");p.add_argument("--limit",type=int,default=3)
    p=sub.add_parser("read");p.add_argument("uri");p.add_argument("--scope",choices=SCOPES,default="approved")
    p=sub.add_parser("index");p.add_argument("filename");p.add_argument("--approved",action="store_true",required=True);p.add_argument("--source",required=True,help="Source label or URL for attribution; never fetched")
    return parser.parse_args()
def validate(a):
    if a.cmd=="find":
        if not a.query.strip() or len(a.query)>1000 or not 1<=a.limit<=5:raise ValueError("Query length 1–1000; limit 1–5")
    elif a.cmd=="read":guard_uri(a.uri,a.scope)
    else:
        eligible_file(a.filename)
        if not a.source.strip() or len(a.source)>300:raise ValueError("Specify source label, max 300 characters")
        if re.search(r"(?i)(api[_-]?key|token|secret|password|authorization)=",a.source):raise ValueError("Source label must not include credentials")
def registered_items():
    return json.loads(STALE.read_text()) if STALE.exists() else {}
def entry(c, uri, scope, full=False, *, require_registered=True):
    guard_uri(uri,scope)
    datum=None
    if scope=="approved":
        datum=next((d for d in registered_items().values() if d["uri"]==uri),None)
        if require_registered and datum is None:raise ValueError("Resource not recorded in the approved registry")
    text=c.read(uri)
    b=text.encode("utf-8")
    out={"uri":uri,"sha256":hashlib.sha256(b).hexdigest(),"bytes":len(b),"text":text if full else text[:1600],"truncated":not full and len(text)>1600}
    if datum is not None:
        if datum["indexed_sha256"]!=out["sha256"]:raise ValueError("Indexed source digest changed")
        out["source"]=datum["source"]
    return out
def index(c,a):
    p,b=eligible_file(a.filename); h=hashlib.sha256(b).hexdigest()
    registry=registered_items()
    if h in registry:
        existing=registry[h]; r=entry(c,existing["uri"],"approved",True)
        if r["sha256"]!=existing["indexed_sha256"]:raise ValueError("Existing index digest differs; stop rather than overwrite")
        return {"status":"already_indexed",**existing}
    target=SCOPES["approved"]+"/"+h[:24]
    # An interrupted previous run may have materialized the content. Reconcile
    # only its exact content-addressed target, after verifying text and vector.
    from openviking_sdk.errors import NotFoundError
    try:
        c.stat(target)
    except NotFoundError:
        result=c.add_resource(str(p),to=target,wait=True,options={"processing_mode":"vectors_only","create_parent":True,"watch_interval":0})
        if result.get("errors") or result.get("status") in ("error","failed","cancelled"):
            raise RuntimeError("Indexing failed")
    deadline=time.monotonic()+90
    actual=None
    while time.monotonic()<deadline:
        try:
            rows=c.tree(target)
            candidates=[x["uri"] for x in rows if not x.get("isDir",x.get("is_dir",False)) and str(x.get("uri","")).endswith(p.suffix)]
            if len(candidates)>1:raise RuntimeError("Imported URI not uniquely resolved")
            if candidates:
                actual=entry(c,candidates[0],"approved",True,require_registered=False)
                if actual["text"].rstrip("\n")!=b.decode("utf-8").rstrip("\n"):
                    raise RuntimeError("Readback differs from staged original")
                hit=c.find(b.decode("utf-8")[:500],target_uri=target,limit=3,options={"level":2,"context_type":"resource"})
                if any(x.get("uri")==actual["uri"] for x in hit.get("resources",[])):break
        except NotFoundError:
            pass
        time.sleep(2)
    else:raise RuntimeError("Readback or vectors not verified; do not register")
    item={"uri":actual["uri"],"source":a.source,"source_sha256":h,"indexed_sha256":actual["sha256"],"indexed_at":datetime.now(timezone.utc).isoformat()}
    registry[h]=item; tmp=STALE.with_suffix(".tmp")
    tmp.write_text(json.dumps(registry,ensure_ascii=False,indent=2));os.chmod(tmp,0o600);tmp.replace(STALE)
    return {"status":"indexed",**item}
def main():
    a=parse();validate(a)
    if a.validate:return
    # Only the documented SDK is used; never change endpoint or inherit external credentials.
    from openviking_sdk import SyncHTTPClient
    c=SyncHTTPClient(url="http://127.0.0.1:1933",api_key="",timeout=120)
    c.initialize()
    try:
        if a.cmd=="index": out=index(c,a)
        elif a.cmd=="read":out=entry(c,a.uri,a.scope,True)
        else:
            r=c.find(a.query,target_uri=SCOPES[a.scope],limit=min(20,a.limit*4) if a.scope=="approved" else a.limit,options={"level":2,"context_type":"resource"})
            out={"scope":a.scope,"matches":[]}
            approved_uris={d["uri"] for d in registered_items().values()} if a.scope=="approved" else None
            for x in r.get("resources",[]):
                if approved_uris is not None and x["uri"] not in approved_uris:continue
                e=entry(c,x["uri"],a.scope); e["score"]=x.get("score");out["matches"].append(e)
                if len(out["matches"])>=a.limit:break
    finally:c.close()
    print(json.dumps({"ok":True,"result":out},ensure_ascii=False))
if __name__=="__main__":
    try:main()
    except (ValueError,UnicodeError) as e:
        print(json.dumps({"ok":False,"error":str(e)},ensure_ascii=False));sys.exit(2)
    except Exception as e:
        # Avoid disclosing file paths, credentials or upstream bodies in error output.
        print(json.dumps({"ok":False,"error":type(e).__name__},ensure_ascii=False));sys.exit(1)
