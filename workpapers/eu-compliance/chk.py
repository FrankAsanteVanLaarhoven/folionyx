import sys,re,subprocess,json,html
def get(u):
    r=subprocess.run(['curl','-sL','-m','25','-A','Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 Chrome/124 Safari/537.36','-H','Accept-Language: en,de;q=0.8','-w','\n__CODE__%{http_code}',u],capture_output=True)
    t=r.stdout.decode('utf-8','ignore'); code=t.rsplit('__CODE__',1)[-1]
    t=html.unescape(re.sub(r'<[^>]+>',' ',t)); t=re.sub(r'\s+',' ',t)
    return code,t
for line in open(sys.argv[1]):
    line=line.strip()
    if not line or line.startswith('#'): continue
    parts=line.split(' | ')
    u=parts[0]; pats=parts[1:]
    code,t=get(u)
    print(f"== {code} {u} len={len(t)}")
    for p in pats:
        ms=[m.start() for m in re.finditer(p,t,re.I)][:2]
        if not ms: print(f"   MISS {p}")
        for s in ms: print(f"   HIT {p}: ...{t[max(0,s-150):s+200]}...")
