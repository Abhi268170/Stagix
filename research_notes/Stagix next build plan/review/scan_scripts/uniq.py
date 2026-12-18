import json,sys,collections
S=['Critical','High','Medium','Low','Negligible','Unknown']
for p in sys.argv[1:]:
    try: d=json.load(open(p))
    except Exception as e: print(p,'NOT READY'); continue
    m1=collections.Counter(); ids={}
    seen=set()
    for m in d['matches']:
        v=m['vulnerability'];a=m['artifact'];k=(v['id'],a['name'],a['version'],a['type'])
        if k in seen: continue
        seen.add(k)
        f='fix' if v.get('fix',{}).get('state')=='fixed' else 'nofix'
        s=v.get('severity') or 'Unknown'
        m1[(s,f)]+=1; ids.setdefault((s,f),set()).add(v['id'])
    dist=d.get('distro',{})
    print(p.split('/')[-1], dist.get('name'),dist.get('version'),'matches',len(seen),'uniqueIDs',len({i for s in ids.values() for i in s}))
    print('   pkg-matches fix/nofix: '+'; '.join('%s %d/%d'%(s,m1[(s,'fix')],m1[(s,'nofix')]) for s in S))
    print('   unique-IDs  fix/nofix: '+'; '.join('%s %d/%d'%(s,len(ids.get((s,'fix'),())),len(ids.get((s,'nofix'),()))) for s in S))
