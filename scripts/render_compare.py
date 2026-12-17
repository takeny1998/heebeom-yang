#!/usr/bin/env python3
from __future__ import annotations
import argparse,json,subprocess,tempfile,sys,mimetypes,re
from base64 import b64encode
from pathlib import Path
from PIL import Image,ImageChops,ImageDraw
from bs4 import BeautifulSoup
from playwright.sync_api import sync_playwright
def embedded(root):
    soup=BeautifulSoup((root/'index.html').read_text(encoding='utf-8'),'html.parser');css=(root/'style.css').read_text(encoding='utf-8')
    for link in soup.select('link[rel="stylesheet"]'):
        st=soup.new_tag('style');st.string=css;link.replace_with(st)
    for img in soup.select('img[src]'):
        f=root/img['src']
        if not f.exists():continue
        mime=mimetypes.guess_type(f.name)[0] or ('image/svg+xml' if f.suffix.lower()=='.svg' else 'application/octet-stream')
        img['src']='data:'+mime+';base64,'+b64encode(f.read_bytes()).decode()
    return str(soup)
def visual_diff_required(root,base_sha):
    meta=json.loads((root/'guard/portfolio-claims.json').read_text(encoding='utf-8'))
    head=subprocess.run(['git','-C',str(root),'rev-parse','HEAD'],check=True,text=True,stdout=subprocess.PIPE).stdout.strip()
    log=subprocess.run(['git','-C',str(root),'log','--format=%H%x1f%B%x1e',f'{base_sha}..{head}'],check=True,text=True,stdout=subprocess.PIPE).stdout
    required=False;contracts=[]
    for block in [x for x in log.split('\x1e') if x.strip()]:
        sha,body=block.strip().split('\x1f',1)
        parents=subprocess.run(['git','-C',str(root),'rev-list','--parents','-n','1',sha],check=True,text=True,stdout=subprocess.PIPE).stdout.strip().split()
        if len(parents)>2:
            continue
        ids=re.findall(r'^Portfolio-Contract:\s*(\S+)\s*    with sync_playwright() as p:
        kw={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
        if Path('/usr/bin/chromium').exists():kw['executable_path']='/usr/bin/chromium'
        b=p.chromium.launch(**kw);page=b.new_page(viewport={'width':1100,'height':1400},device_scale_factor=1);page.emulate_media(media='print');page.set_content(embedded(root),wait_until='load');page.evaluate('document.fonts.ready')
        info=page.evaluate("""() => ({count:document.querySelectorAll('section[data-page]').length,broken:[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.getAttribute('alt')||'image'),overflow:[...document.querySelectorAll('section[data-page]')].map(s=>({p:s.dataset.page,x:s.scrollWidth-s.clientWidth,y:s.scrollHeight-s.clientHeight}))})""")
        page.locator('section[data-page="4"]').screenshot(path=str(out));b.close();return info
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');ap.add_argument('--base-sha',required=True);ap.add_argument('--artifact-dir',default='artifacts/compare');a=ap.parse_args();root=Path(a.root).resolve();art=root/a.artifact_dir;art.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)/'base';subprocess.run(['git','-C',str(root),'worktree','add','--detach',str(base),a.base_sha],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:ib=render(base,art/'before-page4.png');ia=render(root,art/'after-page4.png')
        finally:subprocess.run(['git','-C',str(root),'worktree','remove','--force',str(base)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    x=Image.open(art/'before-page4.png').convert('RGB');y=Image.open(art/'after-page4.png').convert('RGB');diff=ImageChops.difference(x,y);bbox=diff.getbbox();changed=sum(1 for px in diff.getdata() if max(px)>8);total=x.width*x.height
    vis=Image.new('RGB',x.size,'white');vis.putdata([(min(255,r*6),min(255,g*6),min(255,b*6)) for r,g,b in diff.getdata()]);vis.save(art/'diff-page4.png')
    sheet=Image.new('RGB',(x.width*2,x.height+44),'white');sheet.paste(x,(0,44));sheet.paste(y,(x.width,44));d=ImageDraw.Draw(sheet);d.text((12,12),'BEFORE',fill='black');d.text((x.width+12,12),'AFTER',fill='black');sheet.save(art/'before-after-page4.png')
    require_diff,contracts=visual_diff_required(root,a.base_sha)
    report={'before':ib,'after':ia,'size':x.size,'diffBBox':bbox,'changedPixels':changed,'totalPixels':total,'diffRatio':changed/total,'requiresVisualDiff':require_diff,'contracts':contracts};(art/'render-compare.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    fails=[]
    for name,info in [('before',ib),('after',ia)]:
        if info['count']!=9:fails.append(name+' pageCount')
        if info['broken']:fails.append(name+' broken='+repr(info['broken']))
        bad=[v for v in info['overflow'] if v['x']>1 or v['y']>1]
        if bad:fails.append(name+' overflow='+repr(bad))
    if require_diff and not changed:fails.append('visual diff is zero but contract requires visual change')
    for f in fails:print('FAIL',f)
    print(json.dumps(report,ensure_ascii=False,indent=2));return 1 if fails else 0
if __name__=='__main__':sys.exit(main())
,body,re.M)
        for cid in ids:
            contract=meta.get('contracts',{}).get(cid,{})
            contracts.append(cid)
            required = required or bool(contract.get('requiresVisualDiff',False))
    return required,contracts

def render(root,out):
    with sync_playwright() as p:
        kw={'headless':True,'args':['--no-sandbox','--disable-dev-shm-usage']}
        if Path('/usr/bin/chromium').exists():kw['executable_path']='/usr/bin/chromium'
        b=p.chromium.launch(**kw);page=b.new_page(viewport={'width':1100,'height':1400},device_scale_factor=1);page.emulate_media(media='print');page.set_content(embedded(root),wait_until='load');page.evaluate('document.fonts.ready')
        info=page.evaluate("""() => ({count:document.querySelectorAll('section[data-page]').length,broken:[...document.images].filter(i=>!i.complete||!i.naturalWidth).map(i=>i.getAttribute('alt')||'image'),overflow:[...document.querySelectorAll('section[data-page]')].map(s=>({p:s.dataset.page,x:s.scrollWidth-s.clientWidth,y:s.scrollHeight-s.clientHeight}))})""")
        page.locator('section[data-page="4"]').screenshot(path=str(out));b.close();return info
def main():
    ap=argparse.ArgumentParser();ap.add_argument('--root',default='.');ap.add_argument('--base-sha',required=True);ap.add_argument('--artifact-dir',default='artifacts/compare');a=ap.parse_args();root=Path(a.root).resolve();art=root/a.artifact_dir;art.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        base=Path(td)/'base';subprocess.run(['git','-C',str(root),'worktree','add','--detach',str(base),a.base_sha],check=True,stdout=subprocess.PIPE,stderr=subprocess.PIPE)
        try:ib=render(base,art/'before-page4.png');ia=render(root,art/'after-page4.png')
        finally:subprocess.run(['git','-C',str(root),'worktree','remove','--force',str(base)],stdout=subprocess.PIPE,stderr=subprocess.PIPE)
    x=Image.open(art/'before-page4.png').convert('RGB');y=Image.open(art/'after-page4.png').convert('RGB');diff=ImageChops.difference(x,y);bbox=diff.getbbox();changed=sum(1 for px in diff.getdata() if max(px)>8);total=x.width*x.height
    vis=Image.new('RGB',x.size,'white');vis.putdata([(min(255,r*6),min(255,g*6),min(255,b*6)) for r,g,b in diff.getdata()]);vis.save(art/'diff-page4.png')
    sheet=Image.new('RGB',(x.width*2,x.height+44),'white');sheet.paste(x,(0,44));sheet.paste(y,(x.width,44));d=ImageDraw.Draw(sheet);d.text((12,12),'BEFORE',fill='black');d.text((x.width+12,12),'AFTER',fill='black');sheet.save(art/'before-after-page4.png')
    report={'before':ib,'after':ia,'size':x.size,'diffBBox':bbox,'changedPixels':changed,'totalPixels':total,'diffRatio':changed/total};(art/'render-compare.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
    fails=[]
    for name,info in [('before',ib),('after',ia)]:
        if info['count']!=9:fails.append(name+' pageCount')
        if info['broken']:fails.append(name+' broken='+repr(info['broken']))
        bad=[v for v in info['overflow'] if v['x']>1 or v['y']>1]
        if bad:fails.append(name+' overflow='+repr(bad))
    if not changed:fails.append('visual diff is zero')
    for f in fails:print('FAIL',f)
    print(json.dumps(report,ensure_ascii=False,indent=2));return 1 if fails else 0
if __name__=='__main__':sys.exit(main())
