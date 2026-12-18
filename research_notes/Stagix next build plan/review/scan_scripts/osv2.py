import json,urllib.request,datetime
Q=[("PyPI","claude-agent-sdk","0.2.190"),("PyPI","uv","0.6.6"),("npm","@playwright/mcp","0.0.86"),("npm","@anthropic-ai/claude-code",None),
("Go","github.com/opencontainers/runc","1.2.5"),("Go","github.com/containerd/containerd","1.7.27"),("Go","github.com/docker/docker","28.1.1+incompatible"),("Go","github.com/moby/moby","28.1.1+incompatible"),("Go","stdlib","1.23.8"),("PyPI","hatchling","1.27.0")]
print("UTC",datetime.datetime.utcnow().isoformat())
def post(url,d):
    r=urllib.request.Request(url,json.dumps(d).encode(),{'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(r,timeout=60))
for eco,n,v in Q:
    if v is None: continue
    r=post("https://api.osv.dev/v1/query",{"package":{"name":n,"ecosystem":eco},"version":v})
    vs=r.get("vulns",[])
    print(f"== {eco} {n} {v}: {len(vs)} hits")
    for d in vs:
        fx=sorted({e.get("fixed") for a in d.get("affected",[]) if a.get("package",{}).get("name")==n for rg in a.get("ranges",[]) for e in rg.get("events",[]) if e.get("fixed")})
        sev=[s.get("score") for s in d.get("severity",[])]
        print("  ",d["id"],[a for a in d.get("aliases",[]) if a.startswith(("CVE","GHSA"))],d.get("database_specific",{}).get("severity"),sev,"fixed",fx,"|",(d.get("summary") or d.get("details",""))[:150].replace("\n"," "))
