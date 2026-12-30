#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, re, sys
from pathlib import Path
from bs4 import BeautifulSoup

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
def validate(html, css, design, baseline, expected_pages):
    failures=[]
    if re.search(r'\sstyle\s*=|<style\b',html,re.I):
        failures.append('인라인 스타일 금지')
    stylesheets=BeautifulSoup(html,'html.parser').select('link[rel="stylesheet"]')
    css_bytes=css.encode('utf-8')
    css_version=hashlib.sha1(f'blob {len(css_bytes)}\0'.encode('ascii')+css_bytes).hexdigest()[:12]
    if [link.get('href') for link in stylesheets]!=[f'style.css?v={css_version}']:
        failures.append('공통 스타일 연결 불일치')
    added=sorted(set(page_selectors(css))-set(baseline))
    if added:
        failures.append(f'페이지 전용 CSS 추가: {added}')
    typography=design['typography']
    if typography_tokens(css)!=typography['tokens']:
        failures.append('공통 글꼴 크기 토큰 불일치')
    if typography_rules(css)!=typography['fontSizeRules']:
        failures.append('공통 글꼴 크기 규칙 불일치')
    pages=re.findall(r'<section[^>]*data-page=["\'](\d+)["\']',html)
    if pages!=[str(i) for i in range(1,expected_pages+1)]:
        failures.append(f'페이지 번호 불일치: {pages}')
    return failures

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--root',default='.')
    ap.add_argument('--self-test',action='store_true')
    a=ap.parse_args(); root=Path(a.root).resolve()
    design=json.loads((root/'guard/portfolio-design.json').read_text(encoding='utf-8'))
    baseline=json.loads((root/design['baselinePageSpecificSelectorsFile']).read_text(encoding='utf-8'))['selectors']
    css=(root/'style.css').read_text(encoding='utf-8')
    failures=[]
    for filename,expected_pages in (('index.html',10),('resume.html',0)):
        html=(root/filename).read_text(encoding='utf-8')
        document_failures=validate(html,css,design,baseline,expected_pages)
        if a.self_test and not document_failures:
            mutations=[
                (html+'<p style="font-size:3pt">검문</p>',css,'인라인 스타일 금지'),
                (html.replace('href="style.css?','href="other.css?'),css,'공통 스타일 연결 불일치'),
                (html,css+'\nsection[data-page="7"]{margin:0;}\n','페이지 전용 CSS 추가'),
                (html,css+'\n.fake-component{font-size:8.55pt;}\n','공통 글꼴 크기 규칙 불일치'),
                (html.replace('data-page="1"','data-page="77"') if expected_pages else html+'<section data-page="77"></section>',css,'페이지 번호 불일치'),
            ]
            for mutated_html,mutated_css,expected in mutations:
                if not any(x.startswith(expected) for x in validate(mutated_html,mutated_css,design,baseline,expected_pages)):
                    document_failures.append(f'고의 변형 검출 실패: {expected}')
        failures.extend(f'{filename}: {failure}' for failure in document_failures)
    for failure in failures:
        print('FAIL',failure)
    if not failures:
        print('PASS', '문서 공통 디자인 및 페이지 번호' + (' / 고의 변형 검문' if a.self_test else ''))
    return 1 if failures else 0

if __name__=='__main__': sys.exit(main())
