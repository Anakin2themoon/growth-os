import argparse, hashlib, json, re, stat, zipfile
from pathlib import Path, PurePosixPath
from jsonschema import Draft202012Validator
ROOT=Path(__file__).resolve().parents[1]
def validate(path):
    with zipfile.ZipFile(path) as z:
        infos=z.infolist(); names=set(); folded=set(); total=0
        if len(infos)>2000: raise ValueError('too many entries')
        for i in infos:
            n=i.filename; p=PurePosixPath(n)
            if i.is_dir() or p.is_absolute() or '\\' in n or ':' in n or any(x in ('','.', '..') for x in n.split('/')) or stat.S_ISLNK(i.external_attr>>16): raise ValueError('unsafe path: '+n)
            if n.casefold() in folded: raise ValueError('duplicate path: '+n)
            if p.suffix.lower() not in {'.json','.csv','.webp','.png','.jpg','.jpeg'}: raise ValueError('unsupported file: '+n)
            names.add(n); folded.add(n.casefold()); total+=i.file_size
            if i.file_size>20*1024**2 or total>100*1024**2 or i.file_size/max(1,i.compress_size)>200: raise ValueError('size limit')
        def load(n): return json.loads(z.read(n))
        def schema(n,data): Draft202012Validator(json.loads((ROOT/'schemas'/f'{n}.schema.json').read_text())).validate(data)
        m=load('manifest.json'); schema('manifest',m)
        if tuple(map(int,m['min_core_version'].split('.')))>(7,0,0): raise ValueError('core version too old')
        if names != set(m['files'])|{'manifest.json'}: raise ValueError('file inventory mismatch')
        for n,h in m['files'].items():
            if hashlib.sha256(z.read(n)).hexdigest()!=h: raise ValueError('hash mismatch: '+n)
        e=m['entrypoints']; s=load(e['site']); schema('site',s); schema('pages',load(e['pages']))
        if s['default_locale'] not in s['locales'] or abs(sum(s['intent_weights'].values())-100)>1e-6: raise ValueError('locale/weights invalid')
        if any(s['settings'].get(k) for k in ('paid_calls_enabled','outreach_enabled','auto_publish')): raise ValueError('unsafe initial flags')
        fs={x['key'] for x in s['fields']}; ids=set()
        if len(fs)!=len(s['fields']): raise ValueError('duplicate fields')
        for item in load(e['catalog']):
            if not re.fullmatch('[a-z0-9-]+',item['id']) or item['id'] in ids or item['status']!='draft' or item['kind'] not in ('product','service'): raise ValueError('invalid item')
            ids.add(item['id'])
            if not set(item['attributes'])<=fs: raise ValueError('unknown attribute')
            for a in item['media']:
                if a['path'] not in names or m['files'][a['path']]!=a['sha256']: raise ValueError('media reference invalid')
        for q in load(e['questions']):
            if q['item_id'] not in ids or q['locale'] not in s['locales'] or q['status']!='draft': raise ValueError('question reference invalid')
        for f in load(e['facts']):
            if f['status'] not in ('pending_review','unknown','draft'): raise ValueError('fact must be reviewed after import')
        return {'package_id':m['package_id'],'version':m['version'],'files':len(names),'items':len(ids),'status':'valid_offline'}
if __name__=='__main__':
    p=argparse.ArgumentParser(); p.add_argument('archive'); a=p.parse_args()
    try: print(json.dumps(validate(a.archive),ensure_ascii=False))
    except Exception as e: p.exit(1,'INVALID: '+str(e)+'\n')
