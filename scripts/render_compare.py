#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, mimetypes, re, shutil, subprocess, tempfile
from base64 import b64encode
from pathlib import Path
from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

def embedded(root: Path) -> str:
    soup=BeautifulSoup((root/'index.html').read_text(encoding='utf-8'),'html.parser')
    for link in soup.select('link[rel="stylesheet"]'):
        css=(root/link['href']).read_text(encoding='utf-8')
        style=soup.new_tag('style'); style.string=css; link.replace_with(style)
    for img in soup.select('img[src]'):
        file=root/img['src']
        if not file.exists(): continue
        mime=mimetypes.guess_type(file.name)[0] or ('image/svg+xml' if file.suffix.lower()=='.svg' else 'application/octet-stream')
        img['src']='data:'+mime+';base64,'+b64encode(file.read_bytes()).decode()
    return str(soup)

def git(root:Path,*args:str)->str:
    cp=subprocess.run(['git','-C',str(root),*args],check=True,text=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    return cp.stdout

def contracts_for_range(root:Path,base_sha:str):
    meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    head=git(root,'rev-parse','HEAD').strip()
    log=git(root,'log','--format=%H%x1f%B%x1e',f'{base_sha}..{head}')
    require_diff=False; allowed_pages=set(); contracts=[]; visual_policies=[]
    for block in [x for x in log.split('\x1e') if x.strip()]:
        sha,body=block.strip().split('\x1f',1)
        parents=git(root,'rev-list','--parents','-n','1',sha).strip().split()
        if len(parents)>2: continue
        ids=re.findall(r'^Portfolio-Contract:\s*(\S+)\s*$',body,re.M)
        for cid in ids:
            contract=meta.get('contracts',{}).get(cid,{})
            contracts.append(cid)
            require_diff=require_diff or bool(contract.get('requiresVisualDiff',False))
            allowed_pages.update(int(x) for x in contract.get('visualPages',[]))
            visual_policies.append(contract.get('visualPolicy','required' if contract.get('requiresVisualDiff',False) else 'allow'))
    return require_diff,allowed_pages,contracts,visual_policies

def browser_launch_kwargs():
    kwargs={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
    for candidate in ('google-chrome','google-chrome-stable','chromium','chromium-browser'):
        executable=shutil.which(candidate)
        if executable:
            kwargs['executable_path']=executable; break
    return kwargs

def render(root:Path,output_dir:Path):
    output_dir.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(**browser_launch_kwargs())
        page=browser.new_page(viewport={'width':1100,'height':1400},device_scale_factor=1)
        page.emulate_media(media='print'); page.set_content(embedded(root),wait_until='load'); page.evaluate('document.fonts.ready')
        info=page.evaluate("""() => ({
          count: document.querySelectorAll('section[data-page]').length,
          broken: [...document.images].filter(i => !i.complete || !i.naturalWidth).map(i => i.getAttribute('alt') || 'image'),
          overflow: [...document.querySelectorAll('section[data-page]')].map(s => ({p:Number(s.dataset.page),x:s.scrollWidth-s.clientWidth,y:s.scrollHeight-s.clientHeight}))
        })""")
        for n in range(1,10): page.locator(f'section[data-page="{n}"]').screenshot(path=str(output_dir/f'page-{n}.png'))
        page.pdf(path=str(output_dir.parent/'final-portfolio.pdf'),format='A4',print_background=True,prefer_css_page_size=True,margin={'top':'0','right':'0','bottom':'0','left':'0'})
        if (root/'styles/vendor/pico-2.1.1.classless.min.css').exists():
            info['documentStyles']=page.evaluate("""() => Object.fromEntries(['h1','h2','h3','h4','p','li','figcaption'].map(tag => [tag,[...new Set([...document.querySelectorAll('section[data-page] '+tag)].map(e=>{const s=getComputedStyle(e);return JSON.stringify({fontSize:s.fontSize,lineHeight:s.lineHeight,fontFamily:s.fontFamily,marginBottom:s.marginBottom});}))].map(JSON.parse)]))""")
        pdfinfo=subprocess.check_output(['pdfinfo',str(output_dir.parent/'final-portfolio.pdf')],text=True)
        info['pdfPageCount']=int(re.search(r'^Pages:\s+(\d+)',pdfinfo,re.M).group(1))
        browser.close(); return info

def compare_page(before_path:Path,after_path:Path,artifact_dir:Path,n:int):
    before=Image.open(before_path).convert('RGB'); after=Image.open(after_path).convert('RGB')
    if before.size!=after.size:
        return {'page':n,'sizeBefore':before.size,'sizeAfter':after.size,'sizeChanged':True,'changedPixels':before.width*before.height,'diffRatio':1.0,'diffBBox':[0,0,max(before.width,after.width),max(before.height,after.height)]}
    diff=ImageChops.difference(before,after); bbox=diff.getbbox(); changed=sum(1 for pixel in diff.getdata() if max(pixel)>8); total=before.width*before.height
    visual=Image.new('RGB',before.size,'white'); visual.putdata([(min(255,r*6),min(255,g*6),min(255,b*6)) for r,g,b in diff.getdata()]); visual.save(artifact_dir/f'diff-page-{n}.png')
    sheet=Image.new('RGB',(before.width*2,before.height+44),'white'); sheet.paste(before,(0,44)); sheet.paste(after,(before.width,44)); draw=ImageDraw.Draw(sheet); draw.text((12,12),'BEFORE',fill='black'); draw.text((before.width+12,12),'AFTER',fill='black'); sheet.save(artifact_dir/f'before-after-page-{n}.png')
    return {'page':n,'sizeBefore':before.size,'sizeAfter':after.size,'sizeChanged':False,'changedPixels':changed,'totalPixels':total,'diffRatio':changed/total,'diffBBox':list(bbox) if bbox else None}

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--root',default='.'); ap.add_argument('--base-sha',required=True); ap.add_argument('--artifact-dir',default='artifacts/compare'); a=ap.parse_args()
    root=Path(a.root).resolve(); artifact_dir=root/a.artifact_dir; artifact_dir.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)/'base'
        subprocess.run(['git','-C',str(root),'worktree','add','--detach',str(base),a.base_sha],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:
            before_info=render(base,artifact_dir/'before'); after_info=render(root,artifact_dir/'after')
        finally:
            subprocess.run(['git','-C',str(root),'worktree','remove','--force',str(base)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    comparisons=[compare_page(artifact_dir/'before'/f'page-{n}.png',artifact_dir/'after'/f'page-{n}.png',artifact_dir,n) for n in range(1,10)]
    require_diff,allowed_pages,contracts,visual_policies=contracts_for_range(root,a.base_sha)
    changed_pages=[x['page'] for x in comparisons if x['changedPixels']>0 or x['sizeChanged']]
    report={'before':before_info,'after':after_info,'pages':comparisons,'changedPages':changed_pages,'requiresVisualDiff':require_diff,'allowedVisualPages':sorted(allowed_pages),'visualPolicies':visual_policies,'contracts':contracts}
    (artifact_dir/'render-compare.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    failures=[]
    for name,info in (('before',before_info),('after',after_info)):
        if info.get('pdfPageCount')!=9: failures.append(f"{name} pdfPageCount={info.get('pdfPageCount')}")
        inconsistent={k:v for k,v in info.get('documentStyles',{}).items() if len(v)>1}
        if inconsistent: failures.append(f"{name} inconsistent document styles={inconsistent}")
        if info['count']!=9: failures.append(f"{name} pageCount={info['count']}")
        if info['broken']: failures.append(f"{name} broken={info['broken']!r}")
        bad=[v for v in info['overflow'] if v['x']>1 or v['y']>1]
        if bad: failures.append(f"{name} overflow={bad!r}")
    if require_diff and not changed_pages: failures.append('visual diff is zero but contract requires visual change')
    if 'none' in visual_policies and changed_pages: failures.append(f'visualPolicy=none but changed pages={changed_pages}')
    unexpected=sorted(set(changed_pages)-allowed_pages) if allowed_pages else ([] if not require_diff else changed_pages)
    if unexpected: failures.append(f"unexpected visual changes on pages={unexpected}, allowed={sorted(allowed_pages)}")
    for failure in failures: print('FAIL',failure)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 1 if failures else 0
if __name__=='__main__': raise SystemExit(main())
