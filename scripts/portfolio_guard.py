#!/usr/bin/env python3
from __future__ import annotations
import argparse, fnmatch, html as htmlmod, json, re, subprocess, sys
from pathlib import Path

def norm(v): return re.sub(r'\\s+',' ',v or '').strip()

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
def typography_rules(css):
    css=re.sub(r'/\*.*?\*/','',css,flags=re.S)
    out={}
    for m in re.finditer(r'([^{}]+)\{([^{}]*)\}',css):
        selector=' '.join(m.group(1).strip().split()).replace(', ',',')
        body=m.group(2)
        fm=re.search(r'font-size\s*:\s*([^;]+);',body)
        if fm: out[selector]=fm.group(1).strip()
    return out
def typography_tokens(css):
    root=re.search(r':root\s*\{([^{}]*)\}',css,re.S)
    if not root: return {}
    return {k:v.strip() for k,v in re.findall(r'(--font-[\w-]+)\s*:\s*([^;]+);',root.group(1))}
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
def validate(root,meta):
    results=[]; html=(root/'index.html').read_text(encoding='utf-8'); css=(root/'style.css').read_text(encoding='utf-8')
    results.append(result(not re.search(r'\sstyle\s*=|<style\b',html,re.I),'GLOBAL-HTML-001','inline style/tag 없음'))
    baseline_file=root/meta['global']['baselinePageSpecificSelectorsFile']; base=json.loads(baseline_file.read_text(encoding='utf-8'))['selectors']
    cur=page_selectors(css); added=sorted(set(cur)-set(base))
    results.append(result(not added,'GLOBAL-CSS-001',f'newPageSpecific={added} baselineDebt={len(base)} current={len(cur)}'))
    typo=meta['global'].get('typography',{})
    actual_tokens=typography_tokens(css); expected_tokens=typo.get('tokens',{})
    actual_rules=typography_rules(css); expected_rules=typo.get('fontSizeRules',{})
    token_ok=actual_tokens==expected_tokens
    rule_ok=actual_rules==expected_rules
    results.append(result(token_ok and rule_ok,'GLOBAL-TYPOGRAPHY-001',f'tokens={actual_tokens} rules={actual_rules}'))
    sections=re.findall(r'<section[^>]*data-page=["\'](\d+)["\']',html)
    results.append(result(sections==[str(i) for i in range(1,10)],'GLOBAL-PAGES-001',f'pages={sections}'))
    ledger=meta['global'].get('logicLedger',{}); unresolved=ledger.get('unresolved',[]); bad_excluded=[x.get('id') for x in ledger.get('excludedMaterials',[]) if not norm(x.get('reason',''))]
    results.append(result(not unresolved and not bad_excluded,'GLOBAL-LOGIC-001',f'unresolved={unresolved} excludedWithoutReason={bad_excluded}'))
    for s in meta['global'].get('semanticClaims',[]): result(True,s['id'],s['statement'],'semantic')
    for n in range(1,10):
        spec=meta['pages'][str(n)]; sec=page(html,n); prefix=f'P{n:02d}'
        heads={}
        for i in range(1,5):
            vals=re.findall(rf'<h{i}\b[^>]*>(.*?)</h{i}>',sec,re.S); heads[f'h{i}']=[re.sub('<[^>]+>','',x).strip() for x in vals]
        results.append(result(heads==spec['headings'],prefix+'-HTML-001',f'headings actual={heads}'))
        assets=re.findall(r'<img\b[^>]*\bsrc=["\']([^"\']+)["\']',sec)
        results.append(result(assets==spec['assets'],prefix+'-ASSET-001',f'assets actual={assets}'))
        for idx,a in enumerate(assets,1):
            p=root/a
            results.append(result(p.exists(),f'{prefix}-FILE-{idx:02d}',f'asset={a} exists={p.exists()}'))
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
    return ok
def self_test(root):
    meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    html=(root/'index.html').read_text(encoding='utf-8')
    css=(root/'style.css').read_text(encoding='utf-8')
    sec=page(html,2)
    contract=meta['pages']['2'].get('contentContract',{})
    base_missing=content_missing(sec,contract)
    mutated=sec.replace('특주 옵션','')
    mutated_missing=content_missing(mutated,contract)
    content_ok=not any(base_missing.values()) and any(mutated_missing.values())
    typo=meta['global'].get('typography',{})
    good_tokens=typography_tokens(css)==typo.get('tokens',{})
    good_rules=typography_rules(css)==typo.get('fontSizeRules',{})
    mutated_css=css+'\n.fake-component{font-size:8.55pt;}\n'
    mutation_detected=typography_rules(mutated_css)!=typo.get('fontSizeRules',{})
    ok1=result(content_ok,'SELF-content-claim',f'baseMissing={base_missing} mutatedMissing={mutated_missing}','self-test')
    ok2=result(good_tokens and good_rules and mutation_detected,'SELF-typography-token',f'baseTokens={good_tokens} baseRules={good_rules} mutationDetected={mutation_detected}','self-test')
    return bool(ok1 & ok2)
def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default='.'); ap.add_argument('--base-sha'); ap.add_argument('--head-sha'); ap.add_argument('--self-test',action='store_true'); a=ap.parse_args(); root=Path(a.root).resolve(); meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    if a.self_test: ok=self_test(root)
    else:
        static_ok=validate(root,meta)
        contract_ok=validate_contracts(root,meta,a.base_sha,a.head_sha)
        ok=bool(static_ok & contract_ok)
    return 0 if ok else 1
if __name__=='__main__': sys.exit(main())
