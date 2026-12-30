#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, mimetypes, shutil, subprocess, tempfile
from base64 import b64encode
from pathlib import Path
from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright
from pypdf import PdfReader

def embedded(root: Path,filename: str) -> str:
    soup=BeautifulSoup((root/filename).read_text(encoding='utf-8'),'html.parser')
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

def render(root:Path,output_dir:Path,filename='index.html'):
    output_dir.mkdir(parents=True,exist_ok=True)
    with sync_playwright() as playwright:
        browser=playwright.chromium.launch(**browser_launch_kwargs())
        page=browser.new_page(viewport={'width':1100,'height':1400},device_scale_factor=1)
        page.emulate_media(media='screen' if filename=='resume.html' else 'print'); page.set_content(embedded(root,filename),wait_until='load'); page.evaluate('document.fonts.ready')
        info=page.evaluate("""() => ({
          count: document.querySelectorAll('section[data-page]').length,
          broken: [...document.images].filter(i => !i.complete || !i.naturalWidth).map(i => i.getAttribute('alt') || 'image'),
          overflow: [...document.querySelectorAll('section[data-page]')].map(s => ({p:Number(s.dataset.page),x:s.scrollWidth-s.clientWidth,y:s.scrollHeight-s.clientHeight}))
        })""")
        if filename=='resume.html':
            page.wait_for_selector('main.resume.is-paginated')
            info['screenPages']=page.locator('.resume-page').count()
            info['pageOverflow']=page.locator('.resume-page-content').evaluate_all("""nodes => nodes.map((n,i) => ({p:i+1,x:n.scrollWidth-n.clientWidth,y:n.scrollHeight-n.clientHeight}))""")
            blocks=page.locator('main.resume header,main.resume .entry').evaluate_all("""nodes => nodes.map(s => ({
              heading:s.querySelector('.display,h1,h2,h3,h4,.item-name').textContent,
              text:s.innerText,
              screenPage:[...document.querySelectorAll('.resume-page')].indexOf(s.closest('.resume-page'))+1,
              x:s.scrollWidth-s.clientWidth,y:s.scrollHeight-s.clientHeight
            }))""")
            info['overflow']=[{'block':b['heading'],'x':b['x'],'y':b['y']} for b in blocks]
            for i in range(info['screenPages']):
                page.locator('.resume-page').nth(i).screenshot(path=str(output_dir/f'screen-{i+1}.png'))
            page.emulate_media(media='print')
        for n in range(1,info['count']+1):
            locator=page.locator(f'section[data-page="{n}"]')
            if locator.count()==1: locator.screenshot(path=str(output_dir/f'page-{n}.png'))
        pdf_path=output_dir.parent/('final-resume.pdf' if filename=='resume.html' else 'final-portfolio.pdf')
        page.pdf(path=str(pdf_path),format='A4',print_background=True,prefer_css_page_size=True,margin={'top':'0','right':'0','bottom':'0','left':'0'})
        reader=PdfReader(pdf_path)
        info['pdfCount']=len(reader.pages)
        if filename=='resume.html':
            texts=[''.join(p.extract_text().split()) for p in reader.pages]
            info['emptyPages']=[i+1 for i,t in enumerate(texts) if not t]
            info['blocks']=[{'heading':b['heading'],'screenPage':b['screenPage'],'pages':[i+1 for i,t in enumerate(texts) if ''.join(b['text'].split()) in t]} for b in blocks]
            subprocess.run(['pdftoppm','-png','-r','96',str(pdf_path),str(output_dir/'page')],check=True)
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
    resume_info=render(root,artifact_dir/'resume','resume.html')
    comparisons=[compare_page(artifact_dir/'before'/f'page-{n}.png',artifact_dir/'after'/f'page-{n}.png',artifact_dir,n) for n in range(1,12) if (artifact_dir/'before'/f'page-{n}.png').exists() and (artifact_dir/'after'/f'page-{n}.png').exists()]
    changed_pages=[x['page'] for x in comparisons if x['changedPixels']>0 or x['sizeChanged']]
    report={'before':before_info,'after':after_info,'pages':comparisons,'changedPages':changed_pages,'resume':resume_info}
    (artifact_dir/'render-compare.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    failures=[]
    for filename,info,expected_pages in (('index.html',after_info,11),('resume.html',resume_info,None)):
        expected_html_pages=0 if filename=='resume.html' else expected_pages
        if info['count']!=expected_html_pages: failures.append(f"{filename}: pageCount={info['count']}")
        if expected_pages is not None and info['pdfCount']!=expected_pages: failures.append(f"{filename}: pdfPageCount={info['pdfCount']}")
        if filename=='resume.html':
            if info['emptyPages']: failures.append(f"{filename}: emptyPages={info['emptyPages']!r}")
            if info['pdfCount']!=info['screenPages']: failures.append(f"{filename}: screen/pdf page count mismatch")
            bad_pages=[v for v in info['pageOverflow'] if v['x']>1 or v['y']>1]
            if bad_pages: failures.append(f"{filename}: pageOverflow={bad_pages!r}")
            split=[b for b in info['blocks'] if b['pages']!=[b['screenPage']]]
            if split: failures.append(f"{filename}: splitBlocks={split!r}")
        if info['broken']: failures.append(f"{filename}: broken={info['broken']!r}")
        bad=[v for v in info['overflow'] if v['x']>1 or v['y']>1]
        if bad: failures.append(f"{filename}: overflow={bad!r}")
    for failure in failures: print('FAIL',failure)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    return 1 if failures else 0
if __name__=='__main__': raise SystemExit(main())
