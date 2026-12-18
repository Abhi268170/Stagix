import json, sys, collections
kev = {v['cveID'] for v in json.load(open('/tmp/claude-1000/s/167284657194/scratchpad/kev/kev.json'))['vulnerabilities']}
SEV = ['Critical', 'High', 'Medium', 'Low', 'Negligible', 'Unknown']
for path in sys.argv[1:]:
    d = json.load(open(path))
    ms = d['matches']
    print('\n=====', path)
    dist = d.get('distro', {})
    print('distro:', dist.get('name'), dist.get('version'), '| target:', d.get('source', {}).get('target', {}).get('userInput'),
          '| db built:', d.get('descriptor', {}).get('db', {}).get('status', {}).get('built'),
          '| ts:', d.get('descriptor', {}).get('timestamp'))
    cnt = collections.Counter(); seen = set(); rows = []; kevhits = []; types = collections.Counter()
    for m in ms:
        v = m['vulnerability']; a = m['artifact']
        key = (v['id'], a['name'], a['version'], a['type'])
        if key in seen:
            continue
        seen.add(key)
        sev = v.get('severity') or 'Unknown'
        fx = v.get('fix', {})
        state = fx.get('state')
        fixed = 'fix' if state == 'fixed' else 'nofix'
        cnt[(sev, fixed)] += 1
        if state == 'wont-fix': cnt[(sev, 'wontfix')] += 1
        types[(a['type'], sev)] += 1
        ids = {v['id']} | {r['id'] for r in m.get('relatedVulnerabilities', [])}
        cves = sorted(i for i in ids if i.startswith('CVE-'))
        inkev = bool(ids & kev) or bool(v.get('knownExploited'))
        if inkev: kevhits.append((v['id'], a['name'], a['version'], sev, ','.join(fx.get('versions', []))))
        epss = max([e.get('epss', 0) for e in v.get('epss', [])] or [0])
        if sev in ('Critical', 'High'):
            rows.append((SEV.index(sev), a['type'], a['name'], a['version'], ','.join(fx.get('versions', [])) or '-', state, v['id'], ','.join(c for c in cves if c != v['id']), 'KEV' if inkev else '', '%.4f' % epss))
    print('total unique matches:', len(seen), '(raw', len(ms), ')')
    for s in SEV:
        print('  %-10s fix=%-4d nofix=%-4d (of which wont-fix=%d)' % (s, cnt[(s, 'fix')], cnt[(s, 'nofix')], cnt[(s, 'wontfix')]))
    print('by type:', dict(sorted(((k[0], k[1]), v) for k, v in types.items() if k[1] in ('Critical', 'High'))))
    print('KEV:', kevhits)
    print('| sev | type | package | installed | fixed | state | id | alias | KEV | EPSS |')
    for r in sorted(rows):
        print('| ' + ' | '.join([SEV[r[0]]] + list(r[1:])) + ' |')
