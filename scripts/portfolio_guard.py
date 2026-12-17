#!/usr/bin/env python3
from __future__ import annotations
import argparse,fnmatch,hashlib,json,re,subprocess,sys
from pathlib import Path
from xml.etree import ElementTree as ET

STYLE={'style','class','fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','stroke-dasharray','stroke-dashoffset','fill-opacity','stroke-opacity','opacity','color','font-family','font-size','font-weight','font-style','text-decoration','paint-order','vector-effect','shape-rendering','text-rendering','filter'}
def q(n):return n.split('}',1)[-1]
def norm(v):return re.sub(r'\s+',' ',v or '').strip()
def records_text(text):
    root=ET.fromstring(text);out=[]
    def walk(n,path):
        attrs=[]
        for k,v in sorted(n.attrib.items(),key=lambda x:q(x[0])):
            s=q(k)
            if s in STYLE:continue
            if s=='href' and len(v)>256:v='sha256:'+hashlib.sha256(v.encode()).hexdigest()
            attrs.append([s,v])
        out.append({'path':path,'tag':q(n.tag),'attrs':attrs,'text':norm(n.text)})
        for i,c in enumerate(list(n)):walk(c,f'{path}/{i}')
    walk(root,'0');return out
def digest(r):return hashlib.sha256(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def git(root,*args):
    p=subprocess.run(['git','-C',str(root),*args],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode:raise RuntimeError(p.stderr.strip() or p.stdout.strip())
    return p.stdout
def page(html,n):
    m=re.search(rf'<section[^>]*data-page=["\']{n}["\'][\s\S]*?(?=<section[^>]*data-page=["\']{n+1}["\']|</article>|</main>)',html)
    return m.group(0) if m else ''
def page_selectors(css):
    css=re.sub(r'/\*.*?\*/','',css,flags=re.S);out=set()
    for m in re.finditer(r'([^{}]+)\{',css):
        raw=m.group(1).strip()
        if raw.startswith('@'):continue
        for sel in raw.split(','):
            s=' '.join(sel.split())
            if re.search(r'#[A-Za-z]|\[data-page=["\']?\d|\.page-\d',s):out.add(s)
    return sorted(out)
def result(ok,id,msg,kind='machine'):
    print(('PASS' if ok else 'FAIL'),id,f'[{kind}]',msg);return ok
def validate(root,meta):
    ok=True;html=(root/'index.html').read_text(encoding='utf-8');css=(root/'style.css').read_text(encoding='utf-8')
    ok &= result(not re.search(r'\sstyle\s*=|<style\b',html,re.I),'GLOBAL-HTML-001','inline style/tag 없음')
    cur=page_selectors(css);base=meta['global']['baselinePageSpecificSelectors'];added=sorted(set(cur)-set(base))
    ok &= result(not added,'GLOBAL-CSS-001',f'newPageSpecific={added} baselineDebt={len(base)} current={len(cur)}')
    for s in meta['global'].get('semanticClaims',[]):result(True,s['id'],'DECLARED: '+s['statement'],'semantic')
    p4=meta['pages']['4'];sec=page(html,4);heads={}
    for i in range(1,5):
        vals=re.findall(rf'<h{i}\b[^>]*>(.*?)</h{i}>',sec,re.S);heads[f'h{i}']=[re.sub('<[^>]+>','',x).strip() for x in vals]
    ok &= result(heads==p4['headings'],'P04-HTML-001',f'actual={heads}')
    m=re.search(r'<figure\b([^>]*)>[\s\S]*?<img\b[^>]*\bsrc=["\']([^"\']+)["\']',sec);cm=re.search(r'\bclass=["\']([^"\']+)["\']',m.group(1)) if m else None
    actual={'src':m.group(2) if m else None,'class':cm.group(1) if cm else None};expected={'src':p4['asset'],'class':p4['figureClass']}
    ok &= result(actual==expected,'P04-ASSET-001',f'actual={actual}')
    asset=root/p4['asset'];rec=records_text(asset.read_text(encoding='utf-8'));d=digest(rec);rt=ET.parse(asset).getroot();imgs=sum(q(x.tag)=='image' for x in rt.iter())
    ok &= result(d==p4['structureSha256'],'P04-SVG-001',f'digest={d} elements={len(rec)}')
    ok &= result(imgs==p4['imageCount'] and rt.attrib.get('viewBox')==p4['viewBox'],'P04-SVG-002',f'images={imgs} viewBox={rt.attrib.get("viewBox")}')
    for s in p4.get('semanticClaims',[]):result(True,s['id'],'DECLARED: '+s['statement'],'semantic')
    return ok
def validate_contracts(root,meta,base,head):
    if not base or not head or set(base)=={'0'}:return result(True,'CONTRACT-SKIP','비교 SHA 없음','contract')
    ok=True;blocks=[x for x in git(root,'log','--format=%H%x1f%B%x1e',f'{base}..{head}').split('\x1e') if x.strip()]
    for b in blocks:
        sha,body=b.strip().split('\x1f',1);rid='CONTRACT-'+sha[:8]
        parents=git(root,'rev-list','--parents','-n','1',sha).strip().split()
        if len(parents)>2:
            ok &= result(True,rid,f'merge commit skipped parents={parents[1:]}','contract')
            continue
        ids=re.findall(r'^Portfolio-Contract:\s*(\S+)\s*        c=meta['contracts'].get(ids[0])
        if not c:ok &= result(False,rid,'unknown contract '+ids[0],'contract');continue
        changed=[x for x in git(root,'diff-tree','--no-commit-id','--name-only','-r',sha).splitlines() if x]
        bad=[p for p in changed if not any(fnmatch.fnmatch(p,x) for x in c['allowedFiles'])]
        ok &= result(not bad,rid,f'contract={ids[0]} changed={changed} disallowed={bad}','contract')
        if not bad and c.get('changeType')=='style-only':
            parent=git(root,'rev-parse',f'{sha}^').strip();t=c['target'];a=records_text(git(root,'show',f'{parent}:{t}'));z=records_text(git(root,'show',f'{sha}:{t}'))
            ok &= result(a==z,ids[0]+'-STYLE-ONLY',f'before={digest(a)} after={digest(z)}','contract')
    return ok
def self_test(root):
    t=(root/'assets/portfolio-14-restyled-v35.svg').read_text(encoding='utf-8');base=records_text(t);tests=[]
    r=ET.fromstring(t);n=next(e for e in r.iter() if 'fill' in e.attrib);n.set('fill','#123456');tests.append(('style-only',records_text(ET.tostring(r,encoding='unicode'))==base,True))
    r=ET.fromstring(t);r.set('viewBox','0 0 1353 1383');tests.append(('viewBox',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t);parents={c:p for p in r.iter() for c in p};n=next(e for e in r.iter() if q(e.tag)=='image');parents[n].remove(n);tests.append(('icon-delete',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t);n=next(e for e in r.iter() if 'x' in e.attrib);n.set('x',str(float(n.attrib['x'])+1));tests.append(('x-change',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    ok=True
    for name,a,e in tests:ok &= result(a==e,'SELF-'+name,f'actualEqual={a} expectedEqual={e}','self-test')
    return ok
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');ap.add_argument('--base-sha');ap.add_argument('--head-sha');ap.add_argument('--self-test',action='store_true');a=ap.parse_args();root=Path(a.root).resolve();meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    ok=self_test(root) if a.self_test else (validate(root,meta) and validate_contracts(root,meta,a.base_sha,a.head_sha))
    return 0 if ok else 1
if __name__=='__main__':sys.exit(main())
,body,re.M)
        if len(ids)!=1:ok &= result(False,rid,f'footer actual={ids}','contract');continue
        c=meta['contracts'].get(ids[0])
        if not c:ok &= result(False,rid,'unknown contract '+ids[0],'contract');continue
        changed=[x for x in git(root,'diff-tree','--no-commit-id','--name-only','-r',sha).splitlines() if x]
        bad=[p for p in changed if not any(fnmatch.fnmatch(p,x) for x in c['allowedFiles'])]
        ok &= result(not bad,rid,f'contract={ids[0]} changed={changed} disallowed={bad}','contract')
        if not bad and c.get('changeType')=='style-only':
            parent=git(root,'rev-parse',f'{sha}^').strip();t=c['target'];a=records_text(git(root,'show',f'{parent}:{t}'));z=records_text(git(root,'show',f'{sha}:{t}'))
            ok &= result(a==z,ids[0]+'-STYLE-ONLY',f'before={digest(a)} after={digest(z)}','contract')
    return ok
def self_test(root):
    t=(root/'assets/portfolio-14-restyled-v35.svg').read_text(encoding='utf-8');base=records_text(t);tests=[]
    r=ET.fromstring(t);n=next(e for e in r.iter() if 'fill' in e.attrib);n.set('fill','#123456');tests.append(('style-only',records_text(ET.tostring(r,encoding='unicode'))==base,True))
    r=ET.fromstring(t);r.set('viewBox','0 0 1353 1383');tests.append(('viewBox',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t);parents={c:p for p in r.iter() for c in p};n=next(e for e in r.iter() if q(e.tag)=='image');parents[n].remove(n);tests.append(('icon-delete',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t);n=next(e for e in r.iter() if 'x' in e.attrib);n.set('x',str(float(n.attrib['x'])+1));tests.append(('x-change',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    ok=True
    for name,a,e in tests:ok &= result(a==e,'SELF-'+name,f'actualEqual={a} expectedEqual={e}','self-test')
    return ok
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');ap.add_argument('--base-sha');ap.add_argument('--head-sha');ap.add_argument('--self-test',action='store_true');a=ap.parse_args();root=Path(a.root).resolve();meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    ok=self_test(root) if a.self_test else (validate(root,meta) and validate_contracts(root,meta,a.base_sha,a.head_sha))
    return 0 if ok else 1
if __name__=='__main__':sys.exit(main())
