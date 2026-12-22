import json, sys
per = json.load(open(sys.argv[1], encoding='utf-8'))
never = [int(i) for i, v in per.items() if not v['hits'] and not v['differ']]
json.dump(never, open(sys.argv[2], 'w'))
print(len(never))
