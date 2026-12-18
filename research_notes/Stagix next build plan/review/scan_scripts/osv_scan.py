import json,re,sys,urllib.request,datetime
lock=open('/home/abhi/stagix/uv.lock').read()
pk=re.findall(r'\[\[package\]\]\nname = "([^"]+)"\nversion = "([^"]+)"\n(source = \{[^\n]*\})?',lock)
pk=[(n,v,s) for n,v,s in pk]
print("scan time UTC",datetime.datetime.utcnow().isoformat(),"packages",len(pk))
def post(url,d):
    r=urllib.request.Request(url,json.dumps(d).encode(),{'Content-Type':'application/json'})
    return json.load(urllib.request.urlopen(r,timeout=60))
qs=[{"package":{"name":n,"ecosystem":"PyPI"},"version":v} for n,v,s in pk]
res=post("https://api.osv.dev/v1/querybatch",{"queries":qs})["results"]
for (n,v,s),r in zip(pk,res):
    ids=[x["id"] for x in r.get("vulns",[])]
    print(f"{n}=={v} {s[:40]} -> {ids or 'clean'}")
    for i in ids:
        d=json.load(urllib.request.urlopen("https://api.osv.dev/v1/vulns/"+i,timeout=60))
        fx=[e.get("fixed") for a in d.get("affected",[]) for rg in a.get("ranges",[]) for e in rg.get("events",[]) if e.get("fixed")]
        print("   ",i,d.get("aliases"),d.get("severity"),d.get("database_specific",{}).get("severity"),"fixed",fx,"|",(d.get("summary") or d.get("details",""))[:200])
