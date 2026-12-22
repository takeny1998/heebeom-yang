#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, mimetypes, shutil, subprocess, tempfile
from base64 import b64encode
from pathlib import Path
from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright

def embedded(root: Path) -> str:
    soup=BeautifulSoup((root/'index.html').read_text(encoding='utf-8'),'html.parser')
    css=(root/'style.css').read_text(encoding='utf-8')
    for link in soup.select('link[rel="stylesheet"]'):
        style=soup.new_tag('style'); style.string=css; link.replace_with(style)
    for img in soup.select('img[src]'):
        file=root/img['src']
        if not file.exists(): continue
        mime=mimetypes.guess_type(file.name)[0] or ('image/svg+xml' if file.suffix.lower()=='.svg' else 'application/octet-stream')
        img['src']='data:'+mime+';base64,'+b64encode(file.read_bytes()).decode()
    return str(soup)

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
        for n in range(1,10):
            locator=page.locator(f'section[data-page="{n}"]')
            if locator.count()==1: locator.screenshot(path=str(output_dir/f'page-{n}.png'))
        page.pdf(path=str(output_dir.parent/'final-portfolio.pdf'),format='A4',print_background=True,prefer_css_page_size=True,margin={'top':'0','right':'0','bottom':'0','left':'0'})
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
    comparisons=[compare_page(artifact_dir/'before'/f'page-{n}.png',artifact_dir/'after'/f'page-{n}.png',artifact_dir,n) for n in range(1,10) if (artifact_dir/'before'/f'page-{n}.png').exists() and (artifact_dir/'after'/f'page-{n}.png').exists()]
    changed_pages=[x['page'] for x in comparisons if x['changedPixels']>0 or x['sizeChanged']]
    report={'before':before_info,'after':after_info,'pages':comparisons,'changedPages':changed_pages}
    (artifact_dir/'render-compare.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    failures=[]
    if after_info['count']!=9: failures.append(f"pageCount={after_info['count']}")
    if after_info['broken']: failures.append(f"broken={after_info['broken']!r}")
    bad=[v for v in after_info['overflow'] if v['x']>1 or v['y']>1]
    if bad: failures.append(f"overflow={bad!r}")
    for failure in failures: print('FAIL',failure)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 1 if failures else 0
if __name__=='__main__': raise SystemExit(main())
