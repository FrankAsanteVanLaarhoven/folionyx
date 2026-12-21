import sys,re,xml.etree.ElementTree as ET,email.utils,datetime,json
def strip(ns): return re.sub(r'\{.*?\}','',ns)
def parse(fn):
    t=ET.parse(fn).getroot(); out=[]
    for e in t.iter():
        if strip(e.tag) in('entry','item'):
            d={strip(c.tag):(c.text or '').strip() for c in e}
            for c in e:
                if strip(c.tag)=='link' and c.get('href'): d['link']=c.get('href')
            date=d.get('updated') or d.get('published') or d.get('pubDate') or d.get('date') or ''
            out.append((date,d.get('title',''),d.get('link',''),re.sub(r'<[^>]+>','',d.get('summary') or d.get('description') or d.get('content') or '')[:300]))
    return out
for fn in sys.argv[1:]:
    print('=====',fn)
    for x in parse(fn)[:int(60)]: print(' | '.join(x))
