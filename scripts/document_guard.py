#!/usr/bin/env python3
"""독립 문서 스타일 계약: 승인된 원본 CSS와 의미 기반 HTML만 허용."""
import argparse, hashlib, json, re, subprocess, sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
VENDOR = {
    "styles/vendor/pico-2.1.1.classless.min.css": "3e199525fcf2131dc867018833d00ccbc185ab23",
    "styles/vendor/paper-0.4.1.min.css": "265a7719152850200bca266c6f63077790c3cded"
}
CSS_FILES = set(VENDOR) | {"diagrams/diagram.css"}
TAGS = set("html head meta title link body section h1 h2 h3 h4 p strong ul li a figure img footer span figcaption table caption thead tr th tbody td div code pre".split())
ATTRS = {
    "html": {"lang", "data-theme"},
    "meta": {"charset", "name", "content"},
    "link": {"href", "rel"},
    "body": {"class"},
    "section": {"id", "aria-labelledby", "class", "data-page"},
    "a": {"href", "rel"},
    "img": {"src", "alt"},
    "th": {"scope"},
    **{f"h{i}": {"id"} for i in range(1,5)},
}
VOID = {"meta", "link", "img"}

class Document(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.errors, self.links, self.pages, self.stack = [], [], [], []
        self.bodies = 0
    def handle_starttag(self, tag, attrs):
        d = dict(attrs)
        self.errors += [f"attribute {tag}:{k}" for k in d if k not in ATTRS.get(tag,set())]
        if len(d) != len(attrs): self.errors.append(f"duplicate attribute {tag}")
        if tag not in TAGS: self.errors.append(f"tag {tag}")
        if tag == "html" and d != {"lang":"ko","data-theme":"light"}: self.errors.append("html theme")
        if tag == "link":
            if self.stack != ["html","head"] or d.get("rel") != "stylesheet": self.errors.append("link context")
            self.links.append(d.get("href"))
        if tag == "body":
            self.bodies += 1
            if d.get("class") != "A4": self.errors.append("body class")
        if tag == "section":
            if "data-page" in d:
                self.pages.append(d["data-page"])
                if d.get("class") != "sheet padding-10mm" or self.stack != ["html","body"]:
                    self.errors.append("sheet class or nesting")
            elif "class" in d:
                self.errors.append("custom section class")
        if tag == "img" and not re.fullmatch(r"assets/[A-Za-z0-9._-]+\.(svg|png|jpg|jpeg|webp)", d.get("src") or ""):
            self.errors.append("image source")
        if tag == "a" and not (d.get("href") or "").startswith("https://"): self.errors.append("link URL")
        if tag not in VOID: self.stack.append(tag)
    def handle_startendtag(self, tag, attrs):
        self.handle_starttag(tag, attrs)
        if tag not in VOID: self.handle_endtag(tag)
    def handle_endtag(self, tag):
        if not self.stack or self.stack[-1] != tag:
            self.errors.append(f"closing {tag}")
        else: self.stack.pop()

def html_errors(html):
    p=Document(); p.feed(html); p.close()
    if p.links != list(VENDOR): p.errors.append("stylesheet inventory/order")
    if p.pages != [str(i) for i in range(1,10)] or p.bodies != 1 or p.stack: p.errors.append("document/page structure")
    return p.errors

def blob_sha(data):
    return hashlib.sha1(f"blob {len(data)}\0".encode()+data).hexdigest()

def css_errors(files, inventory):
    errors=[]
    if set(inventory)!=CSS_FILES: errors.append(f"CSS inventory {sorted(inventory)}")
    for path, sha in VENDOR.items():
        if path not in files or blob_sha(files[path])!=sha: errors.append(f"vendor hash {path}")
    return errors

def main():
    ap=argparse.ArgumentParser(); ap.add_argument("--self-test", action="store_true"); a=ap.parse_args()
    html=(ROOT/"index.html").read_text()
    files={k:(ROOT/k).read_bytes() for k in VENDOR}
    inventory={x for x in subprocess.check_output(["git","-C",str(ROOT),"ls-files"],text=True).splitlines() if x.lower().endswith(".css")}
    errors=html_errors(html)+css_errors(files,inventory)
    print("DOCUMENT", "FAIL" if errors else "PASS", errors)
    failed=bool(errors)
    if a.self_test:
        mutations={
            "inline-style":html.replace("<p>","<p style='margin:0'>",1),
            "style-tag":html.replace("</head>","<style>p{margin:0}</style></head>",1),
            "custom-class":html.replace("<p>","<p class='custom'>",1),
            "sheet-override":html.replace("sheet padding-10mm","sheet padding-15mm",1),
            "extra-stylesheet":html.replace("</head>","<link rel='stylesheet' href='custom.css'/></head>",1),
            "external-stylesheet":html.replace(next(iter(VENDOR)),"https://example.org/custom.css",1),
            "script":html.replace("</body>","<script>document.body.style.margin=0</script></body>",1),
            "image-sizing":html.replace("<img ","<img width='120' ",1),
            "theme-override":html.replace('data-theme="light"','data-theme="dark"',1),
        }
        for name, mutated in mutations.items():
            ok=mutated!=html and bool(html_errors(mutated))
            print("SELF",name,"PASS" if ok else "FAIL"); failed |= not ok
        for path in files:
            modified=dict(files);modified[path]+=b"\np{margin:0}"
            ok=bool(css_errors(modified,inventory))
            print("SELF vendor",path,"PASS" if ok else "FAIL");failed |= not ok
        ok=bool(css_errors(files,inventory|{"style.css"}))
        print("SELF extra-css","PASS" if ok else "FAIL");failed |= not ok
    return int(failed)

if __name__=="__main__": sys.exit(main())
