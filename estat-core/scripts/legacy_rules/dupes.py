import json, sys, collections
rules = json.load(open(sys.argv[1], encoding='utf-8'))['rules']
t = collections.defaultdict(list)
for i, r in enumerate(rules):
    if r['kind'] == 'calc':
        t[(r['section'], str(r['spec']['target']['r']), r['spec']['target']['c'])].append(i)
conf = {k: v for k, v in t.items() if len(v) > 1}
diff = {k: v for k, v in conf.items() if len({json.dumps(rules[i]['spec'], sort_keys=True) for i in v}) > 1}
print('calc: bir katakka bir nechta qoida:', len(conf), ' shundan qiymati farqli:', len(diff))
for k, v in list(diff.items())[:8]:
    print(k, [rules[i]['note'][:90] for i in v])
    for i in v:
        print('   ', json.dumps(rules[i]['spec']['value'])[:300])
c = collections.Counter((r['section'], json.dumps(r['spec'], sort_keys=True), r.get('severity')) for r in rules if r['kind'] == 'check')
print('check: aynan takror:', sum(n - 1 for n in c.values() if n > 1))
c2 = collections.Counter((r['section'], json.dumps({k: v for k, v in r['spec'].items() if k != 'msg'}, sort_keys=True)) for r in rules if r['kind'] == 'check')
print('check: bir xil shart (xabar/severity boshqa):', sum(n - 1 for n in c2.values() if n > 1))
