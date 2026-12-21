import sys,re,subprocess,html
u=sys.argv[1]; pats=sys.argv[2:]
r=subprocess.run(['curl','-sL','-m','30','-A','Mozilla/5.0 (X11; Linux x86_64) Chrome/124','-H','Accept-Language: en,de;q=0.8',u],capture_output=True)
t=html.unescape(re.sub(r'<[^>]+>',' ',r.stdout.decode('utf-8','ignore')));t=re.sub(r'\s+',' ',t)
W=int(__import__('os').environ.get('W','700'))
print('LEN',len(t))
for p in pats:
  ms=list(re.finditer(p,t,re.I))
  if not ms: print('MISS',p)
  for m in ms[:int(__import__('os').environ.get('N','2'))]: print('>>',p,'::',t[max(0,m.start()-200):m.start()+W]);print()
