import re,sys
t=open(sys.argv[1],errors='ignore').read()
t=re.sub(r'(?s)<(script|style|nav|header|footer|noscript)[^>]*>.*?</\1>',' ',t)
t=re.sub(r'</(p|div|li|tr|h\d|br|table)>','\n',t); t=re.sub(r'</t[dh]>',' | ',t)
t=re.sub(r'<[^>]+>',' ',t)
for a,b in [('&nbsp;',' '),('&amp;','&'),('&#8211;','-'),('&#8217;',"'"),('&rsquo;',"'"),('&ndash;','-'),('&quot;','"')]: t=t.replace(a,b)
t=re.sub(r'[ \t]+',' ',t); t=re.sub(r'\n\s*\n+','\n',t)
open(sys.argv[1]+'.txt','w').write(t); print(sys.argv[1],len(t))
