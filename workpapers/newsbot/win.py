import sys,email.utils,datetime as dt
sys.path.insert(0,'..'); 
import importlib.util
exec(open('../parse.py').read().split("for fn in sys.argv")[0])
def pd(s):
    try: return dt.datetime.fromisoformat(s.replace('Z','+00:00')).astimezone(dt.timezone.utc)
    except Exception:
        try: return email.utils.parsedate_to_datetime(s).astimezone(dt.timezone.utc)
        except Exception: return None
lo=dt.datetime(2026,11,20,tzinfo=dt.timezone.utc)
for fn in sys.argv[1:]:
    print('=====',fn)
    for d,t,l,s in parse(fn):
        p=pd(d)
        if p is None or p>=lo: print(d,'|',t,'|',l,'|',s[:200].replace('\n',' '))
