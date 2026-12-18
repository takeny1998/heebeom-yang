#!/usr/bin/env python3
from __future__ import annotations
import argparse, fnmatch, hashlib, html as htmlmod, json, re, subprocess, sys
from pathlib import Path
from xml.etree import ElementTree as ET

STYLE={'style','class','fill','stroke','stroke-width','stroke-linecap','stroke-linejoin','stroke-dasharray','stroke-dashoffset','fill-opacity','stroke-opacity','opacity','color','font-family','font-size','font-weight','font-style','text-decoration','paint-order','vector-effect','shape-rendering','text-rendering','filter'}
def q(n): return n.split('}',1)[-1]
def norm(v): return re.sub(r'\s+',' ',v or '').strip()
def records_text(text):
    root=ET.fromstring(text); out=[]
    def walk(n,path):
        attrs=[]
        for k,v in sorted(n.attrib.items(),key=lambda x:q(x[0])):
            s=q(k)
            if s in STYLE: continue
            if s=='href' and len(v)>256: v='sha256:'+hashlib.sha256(v.encode()).hexdigest()
            attrs.append([s,v])
        out.append({'path':path,'tag':q(n.tag),'attrs':attrs,'text':norm(n.text)})
        for i,c in enumerate(list(n)): walk(c,f'{path}/{i}')
    walk(root,'0'); return out
def digest(r): return hashlib.sha256(json.dumps(r,ensure_ascii=False,sort_keys=True,separators=(',',':')).encode()).hexdigest()
def git(root,*args):
    p=subprocess.run(['git','-C',str(root),*args],text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    if p.returncode: raise RuntimeError(p.stderr.strip() or p.stdout.strip())
    return p.stdout
def page(html,n):
    m=re.search(rf'<section[^>]*data-page=["\']{n}["\'][\s\S]*?(?=<section[^>]*data-page=["\']{n+1}["\']|</article>|</main>)',html)
    return m.group(0) if m else ''
def page_selectors(css):
    css=re.sub(r'/\*.*?\*/','',css,flags=re.S); out=set()
    for m in re.finditer(r'([^{}]+)\{',css):
        raw=m.group(1).strip()
        if raw.startswith('@'): continue
        for sel in raw.split(','):
            s=' '.join(sel.split())
            if re.search(r'#[A-Za-z]|\[data-page=["\']?\d|\.page-\d',s): out.add(s)
    return sorted(out)
def result(ok,id,msg,kind='machine'):
    label='DECLARED' if kind=='semantic' else ('PASS' if ok else 'FAIL')
    print(label,id,f'[{kind}]',msg)
    return ok if kind!='semantic' else True
def visible_text(fragment):
    return norm(htmlmod.unescape(re.sub(r'<[^>]+>',' ',fragment)))
def content_missing(fragment,contract):
    txt=visible_text(fragment); out={}
    for claim in contract.get('claims',[]): out[claim['id']]=[a for a in claim.get('anchors',[]) if norm(a) not in txt]
    return out
def svg_text(path:Path):
    root=ET.parse(path).getroot()
    return norm(htmlmod.unescape(' '.join(''.join(x.itertext()) for x in root.iter())))
def diagram_contract(asset: Path, contract: dict, claim_id: str):
    rt=ET.parse(asset).getroot(); ok=True
    types={}; meanings=[]; data_edges=[]; data_kinds=[]; data_nodes=[]; edge_attrs={}
    for e in rt.iter():
        t=e.attrib.get('data-uml-type')
        if t: types[t]=types.get(t,0)+1
        if e.attrib.get('data-meaning'): meanings.append(e.attrib['data-meaning'])
        if e.attrib.get('data-edge'): data_edges.append(e.attrib['data-edge'])
        if e.attrib.get('data-kind'): data_kinds.append(e.attrib['data-kind'])
        if e.attrib.get('data-node'): data_nodes.append(e.attrib['data-node'])
        if e.attrib.get('id') and (e.attrib.get('data-source') or e.attrib.get('data-target')):
            edge_attrs[e.attrib['id']]={'source':e.attrib.get('data-source'),'target':e.attrib.get('data-target')}
    if contract.get('exactUmlTypeCounts') is not None:
        ok &= result(types==contract['exactUmlTypeCounts'],claim_id+'-UML-TYPES',f'actual={types}')
    if contract.get('requiredEdges'):
        mismatches=[]
        for edge in contract['requiredEdges']:
            actual=edge_attrs.get(edge['id']); expected={'source':edge['source'],'target':edge['target']}
            if actual!=expected: mismatches.append({'id':edge['id'],'expected':expected,'actual':actual})
        ok &= result(not mismatches,claim_id+'-EDGES',f'mismatches={mismatches}')
    if contract.get('requiredMeanings') is not None:
        ok &= result(meanings==contract['requiredMeanings'],claim_id+'-MEANINGS',f'actual={meanings}')
    if contract.get('requiredDataEdges') is not None:
        ok &= result(data_edges==contract['requiredDataEdges'],claim_id+'-DATA-EDGES',f'actual={data_edges}')
    if contract.get('allowedDataKinds') is not None:
        bad=sorted(set(data_kinds)-set(contract['allowedDataKinds']))
        ok &= result(not bad,claim_id+'-DATA-KINDS',f'actual={data_kinds} bad={bad}')
    if contract.get('requiredDataNodes') is not None:
        ok &= result(data_nodes==contract['requiredDataNodes'],claim_id+'-DATA-NODES',f'actual={data_nodes}')
    return ok

def validate(root,meta):
    results=[]; html=(root/'index.html').read_text(encoding='utf-8'); css=(root/'style.css').read_text(encoding='utf-8')
    results.append(result(not re.search(r'\sstyle\s*=|<style\b',html,re.I),'GLOBAL-HTML-001','inline style/tag 없음'))
    baseline_file=root/meta['global']['baselinePageSpecificSelectorsFile']; base=json.loads(baseline_file.read_text(encoding='utf-8'))['selectors']
    cur=page_selectors(css); added=sorted(set(cur)-set(base))
    results.append(result(not added,'GLOBAL-CSS-001',f'newPageSpecific={added} baselineDebt={len(base)} current={len(cur)}'))
    sections=re.findall(r'<section[^>]*data-page=["\'](\d+)["\']',html)
    results.append(result(sections==[str(i) for i in range(1,10)],'GLOBAL-PAGES-001',f'pages={sections}'))
    ledger=meta['global'].get('logicLedger',{}); unresolved=ledger.get('unresolved',[]); bad_excluded=[x.get('id') for x in ledger.get('excludedMaterials',[]) if not norm(x.get('reason',''))]
    results.append(result(not unresolved and not bad_excluded,'GLOBAL-LOGIC-001',f'unresolved={unresolved} excludedWithoutReason={bad_excluded}'))
    for s in meta['global'].get('semanticClaims',[]): result(True,s['id'],s['statement'],'semantic')
    raster_allowed=set(meta['global'].get('rasterAllowedPages',[]))
    for n in range(1,10):
        spec=meta['pages'][str(n)]; sec=page(html,n); prefix=f'P{n:02d}'
        heads={}
        for i in range(1,5):
            vals=re.findall(rf'<h{i}\b[^>]*>(.*?)</h{i}>',sec,re.S); heads[f'h{i}']=[re.sub('<[^>]+>','',x).strip() for x in vals]
        results.append(result(heads==spec['headings'],prefix+'-HTML-001',f'headings actual={heads}'))
        assets=re.findall(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']',sec)
        results.append(result(assets==spec['assets'],prefix+'-ASSET-001',f'assets actual={assets}'))
        if n not in raster_allowed:
            non_svg=[a for a in assets if not a.lower().endswith('.svg')]
            results.append(result(not non_svg,prefix+'-SVG-001',f'nonSvg={non_svg}'))
        for idx,a in enumerate(assets,1):
            p=root/a
            if not p.exists():
                results.append(result(False,f'{prefix}-FILE-{idx:02d}',f'missing={a}')); continue
            if a.lower().endswith('.svg'):
                try:
                    rt=ET.parse(p).getroot(); foreign=sum(q(x.tag)=='foreignObject' for x in rt.iter())
                    results.append(result(q(rt.tag)=='svg' and foreign==0,f'{prefix}-SVG-{idx+1:03d}',f'root={q(rt.tag)} foreignObject={foreign}'))
                    required=spec.get('requiredSvgText',{}).get(a,[])
                    if required:
                        txt=svg_text(p); missing=[x for x in required if x not in txt]
                        results.append(result(not missing,f'{prefix}-SVG-TEXT-{idx:02d}',f'missing={missing}'))
                    if spec.get('diagramContract',{}).get('asset')==a:
                        results.append(diagram_contract(p,spec['diagramContract'],prefix+'-DIAGRAM'))
                except Exception as e:
                    results.append(result(False,f'{prefix}-SVG-{idx+1:03d}',f'parse error={e}'))
        strict=spec.get('strictSvg')
        if strict:
            asset=root/strict['asset']; rec=records_text(asset.read_text(encoding='utf-8')); d=digest(rec); rt=ET.parse(asset).getroot(); imgs=sum(q(x.tag)=='image' for x in rt.iter())
            results.append(result(d==strict['structureSha256'],prefix+'-STRUCT-001',f'digest={d} elements={len(rec)}'))
            results.append(result(imgs==strict['imageCount'] and rt.attrib.get('viewBox')==strict['viewBox'],prefix+'-STRUCT-002',f'images={imgs} viewBox={rt.attrib.get("viewBox")}'))
        content=spec.get('contentContract')
        if content:
            roles=sorted(set(c.get('role') for c in content.get('claims',[]))); required=sorted(set(content.get('requiredRoles',[])))
            results.append(result(set(required).issubset(set(roles)),prefix+'-CONTENT-ROLES',f'required={required} actual={roles}'))
            missing=content_missing(sec,content)
            for c in content.get('claims',[]): results.append(result(not missing.get(c['id']),c['id'],f"role={c.get('role')} missing={missing.get(c['id'])}"))
        for s in spec.get('semanticClaims',[]): result(True,s['id'],s['statement'],'semantic')
    return all(results)
def validate_contracts(root,meta,base,head):
    if not base or not head or set(base)=={'0'}: return result(True,'CONTRACT-SKIP','비교 SHA 없음','contract')
    ok=True; blocks=[x for x in git(root,'log','--format=%H%x1f%B%x1e',f'{base}..{head}').split('\x1e') if x.strip()]
    for b in blocks:
        sha,body=b.strip().split('\x1f',1); rid='CONTRACT-'+sha[:8]
        parents=git(root,'rev-list','--parents','-n','1',sha).strip().split()
        if len(parents)>2:
            ok &= result(True,rid,f'merge commit skipped parents={parents[1:]}','contract'); continue
        ids=re.findall(r'^Portfolio-Contract:\s*(\S+)\s*$',body,re.M)
        if len(ids)!=1: ok &= result(False,rid,f'footer actual={ids}','contract'); continue
        contract=meta['contracts'].get(ids[0])
        if not contract: ok &= result(False,rid,'unknown contract '+ids[0],'contract'); continue
        changed=[x for x in git(root,'diff-tree','--no-commit-id','--name-only','-r',sha).splitlines() if x]
        bad=[p for p in changed if not any(fnmatch.fnmatch(p,x) for x in contract['allowedFiles'])]
        ok &= result(not bad,rid,f'contract={ids[0]} changed={changed} disallowed={bad}','contract')
        if not bad and contract.get('changeType')=='style-only':
            parent=git(root,'rev-parse',f'{sha}^').strip(); target=contract['target']; before=records_text(git(root,'show',f'{parent}:{target}')); after=records_text(git(root,'show',f'{sha}:{target}'))
            ok &= result(before==after,ids[0]+'-STYLE-ONLY',f'before={digest(before)} after={digest(after)}','contract')
    return ok
def self_test(root):
    t=(root/'assets/portfolio-14-restyled-v35.svg').read_text(encoding='utf-8'); base=records_text(t); tests=[]
    r=ET.fromstring(t); n=next(e for e in r.iter() if 'fill' in e.attrib); n.set('fill','#123456'); tests.append(('style-only',records_text(ET.tostring(r,encoding='unicode'))==base,True))
    r=ET.fromstring(t); r.set('viewBox','0 0 1353 1383'); tests.append(('viewBox',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t); parents={c:p for p in r.iter() for c in p}; n=next(e for e in r.iter() if q(e.tag)=='image'); parents[n].remove(n); tests.append(('icon-delete',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    r=ET.fromstring(t); n=next(e for e in r.iter() if 'x' in e.attrib); n.set('x',str(float(n.attrib['x'])+1)); tests.append(('x-change',records_text(ET.tostring(r,encoding='unicode'))==base,False))
    meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8')); html=(root/'index.html').read_text(encoding='utf-8'); sec=page(html,2); contract=meta['pages']['2'].get('contentContract',{}); base_missing=content_missing(sec,contract); mutated=sec.replace('특주 옵션',''); mutated_missing=content_missing(mutated,contract); tests.append(('content-claim',not any(base_missing.values()) and any(mutated_missing.values()),True))
    ok=True
    for name,a,e in tests: ok &= result(a==e,'SELF-'+name,f'actualEqual={a} expectedEqual={e}','self-test')
    return ok
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default='.'); ap.add_argument('--base-sha'); ap.add_argument('--head-sha'); ap.add_argument('--self-test',action='store_true'); a=ap.parse_args(); root=Path(a.root).resolve(); meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    if a.self_test: ok=self_test(root)
    else:
        static_ok=validate(root,meta)
        contract_ok=validate_contracts(root,meta,a.base_sha,a.head_sha)
        ok=bool(static_ok & contract_ok)
    return 0 if ok else 1
if __name__=='__main__': sys.exit(main())
