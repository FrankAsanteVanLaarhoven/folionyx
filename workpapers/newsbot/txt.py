import sys,re,html
t=open(sys.argv[1],errors='ignore').read()
m=re.search(r'<main.*?</main>',t,flags=re.S); t=m.group(0) if m else t
t=re.sub(r'<script.*?</script>|<style.*?</style>|<svg.*?</svg>','',t,flags=re.S)
t=re.sub(r'</(p|li|h\d|div|tr)>','\n',t); t=re.sub(r'<[^>]+>',' ',t); t=html.unescape(t)
t=re.sub(r'[ \t]+',' ',t); t=re.sub(r'\n\s*\n+','\n',t)
print(t[:int(sys.argv[2]) if len(sys.argv)>2 else 2500])
