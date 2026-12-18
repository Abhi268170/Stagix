import json, sys, collections
kev = {v['cveID'] for v in json.load(open('/tmp/claude-1000/s/167284657194/scratchpad/kev/kev.json'))['vulnerabilities']}
mode = sys.argv[1]  # fix | nofix | keys | count
path = sys.argv[2]
d = json.load(open(path))
seen = set(); g = collections.defaultdict(lambda: {'Critical': [], 'High': []}); allc = collections.Counter()
keynames = set(sys.argv[3:])
for m in d['matches']:
    v = m['vulnerability']; a = m['artifact']
    key = (v['id'], a['name'], a['version'], a['type'])
    if key in seen: continue
    seen.add(key)
    sev = v.get('severity') or 'Unknown'
    fx = v.get('fix', {}); state = fx.get('state')
    allc[(sev, 'fix' if state == 'fixed' else 'nofix')] += 1
    if mode == 'keys':
        if a['name'] in keynames:
            print('%s %s | %s | %s | fix %s (%s)' % (a['name'], a['version'], v['id'], sev, ','.join(fx.get('versions', [])) or '-', state))
        continue
    if sev not in ('Critical', 'High'): continue
    if (state == 'fixed') != (mode == 'fix'): continue
    ids = {v['id']} | {r['id'] for r in m.get('relatedVulnerabilities', [])}
    cve = sorted(i for i in ids if i.startswith('CVE-'))
    label = v['id'] if v['id'].startswith('CVE-') or not cve else '%s (%s)' % (cve[0], v['id'])
    if ids & kev or v.get('knownExploited'): label += ' **[KEV]**'
    src = ''
    for u in a.get('upstreams', []) or []:
        src = u.get('name', '')
    gk = (a['type'], src or a['name'], a['version'], ','.join(fx.get('versions', [])) or ('won\'t fix' if state == 'wont-fix' else 'none yet'))
    g[gk].setdefault('pk', set()).add(a['name'])
    g[gk][sev].append(label)
if mode == 'count':
    print({k: v for k, v in allc.items()})
if mode in ('fix', 'nofix'):
    print('| Type | Source package (binary packages matched) | Installed | Fixed in | Critical | High |')
    print('|---|---|---|---|---|---|')
    for k in sorted(g):
        x = g[k]
        c = sorted(set(x['Critical'])); h = sorted(set(x['High']))
        pk = sorted(x['pk'])
        name = k[1] if pk == [k[1]] else '%s (%s)' % (k[1], ', '.join(pk))
        print('| %s | %s | %s | %s | %s | %s |' % (k[0], name, k[2], k[3], ', '.join(c) or '-', ', '.join(h) or '-'))
