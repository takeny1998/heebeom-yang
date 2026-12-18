"""Independent static and rendered design checks. No renderer imports.
Checks the managed SVG artifacts, not the generator's calculated coordinates.
"""
import argparse, json, re, shutil, subprocess, xml.etree.ElementTree as ET
from pathlib import Path
from html.parser import HTMLParser

ROOT=Path(__file__).resolve().parents[1]
NS='{http://www.w3.org/2000/svg}'
ET.register_namespace('',NS[1:-1])
CSS=(ROOT/'diagrams/diagram.css').read_text()
C=json.loads((ROOT/'diagrams/contract.json').read_text())
ICONS={e.get('id'):e for e in ET.parse(ROOT/'diagrams/icons/tabler-symbols.svg').getroot()}

def check(ok,code,detail=''):
    if not ok:raise ValueError(f'{code}: {detail}')

def tag(e):return e.tag.removeprefix(NS)
def same(a,b):return a.tag==b.tag and a.attrib==b.attrib and (a.text or '').strip()==(b.text or '').strip() and len(a)==len(b) and all(same(x,y) for x,y in zip(a,b))

def static(svg):
    root=ET.fromstring(svg);check(tag(root)=='svg','ROOT')
    defs=root.findall(NS+'defs');check(len(defs)==1,'DEFS')
    styles=root.findall('.//'+NS+'style');check(len(styles)==1 and styles[0] in list(defs[0]) and styles[0].text==CSS,'CSS_SOURCE')
    # All painted elements must use an approved role and may carry geometry only.
    def attrs(e,names):check(set(e.attrib)<=set(names.split()),'ATTR',f'{tag(e)} {e.attrib}')
    def cls(e):return set(e.get('class','').split())
    attrs(root,'width height viewBox role aria-label')
    attrs(defs[0],'');attrs(styles[0],'')
    marker=ET.fromstring(f'<marker xmlns="{NS[1:-1]}" id="arrow" viewBox="0 0 10 8" refX="10" refY="4" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 4L0 8z" class="arrow-marker"/></marker>')
    marker_shapes={'dependency':('M1 1L10 4L1 7','uml-dependency-marker'),'realization':('M1 1L10 4L1 7Z','uml-realization-marker'),'mediated':('M1 1L10 4L1 7','uml-mediated-marker'),'information':('M1 1L10 4L1 7','uml-dependency-marker'),'spill':('M0 0L10 4L0 8z','spill-marker'),'access':('M0 0L10 4L0 8z','access-marker')}
    expected_markers={'arrow':marker}
    for flow,(d,cl) in marker_shapes.items():
        expected_markers[flow]=ET.fromstring(f'<marker xmlns="{NS[1:-1]}" id="{flow}" viewBox="0 0 10 8" refX="10" refY="4" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="{d}" class="{cl}"/></marker>')
    markers=defs[0].findall(NS+'marker');marker_ids={e.get('id') for e in markers}
    check('arrow' in marker_ids and len(marker_ids)==len(markers) and all(e.get('id') in expected_markers and same(e,expected_markers[e.get('id')]) for e in markers),'MARKER')
    seen_icons=set()
    for e in defs[0]:
        if tag(e)=='symbol':
            id=e.get('id');check(id in ICONS and id not in seen_icons and same(e,ICONS[id]),'ICON_SOURCE',id);seen_icons.add(id)
        else:check(tag(e) in ('style','marker'),'DEFS_ROLE',tag(e))
    groups={};header_owners=[];annotations=[];edge_groups=[];paper=0
    themes={'theme-'+s for s in C['themes']}
    for g in root:
        if tag(g)=='defs':continue
        if tag(g)=='rect':
            attrs(g,'class width height');check(cls(g)=={'diagram-paper'},'PAPER');paper+=1;continue
        check(tag(g)=='g','GROUP',tag(g));classes=cls(g);kind=g.get('data-kind');id=g.get('id');owner=g.get('data-owner')
        if 'diagram-container' in classes or 'diagram-node' in classes:
            attrs(g,'id class data-kind data-parent transform');check(id and id not in groups and kind in C['types'],'NODE',id)
            container=kind in ('container','partition');base={'diagram-container' if container else 'diagram-node','kind-'+kind};allowed=base|themes|({'layout-fit','layout-stretch'} if container else set())
            check(base<=classes<=allowed and len(classes&themes)==1 and (not container or len(classes&{'layout-fit','layout-stretch'})==1),'NODE_CLASS',id)
            surface='container-surface' if container else 'node-surface';surfaces=[e for e in g if surface in cls(e)]
            check(len(surfaces)==1,'SURFACE',id);s=surfaces[0]
            variants=C['types'][kind] if kind!='final' else ['final-ring'];check(cls(s)-{surface} in [{v} for v in variants],'SURFACE_CLASS',id)
            expected_tag='circle' if kind in ('initial','final','flow-final') else 'polygon' if kind in ('decision','comment') else 'rect'
            check(tag(s)==expected_tag,'SURFACE_TYPE',id);groups[id]=g
            labels=[e for e in g if cls(e)=={'node-label'}]
            classifier=cls(s)=={'node-surface','classifier'}
            part=cls(s)=={'node-surface','part'}
            caption=cls(s)=={'node-surface','caption'}
            check(sum(cls(e)=={'caption-text'} for e in g)==1 if caption else bool(labels) if classifier or part or kind in ('action','decision','object','comment','label') else len(labels)==(0 if container or kind in ('initial','final','flow-final','pin') else 1),'LABEL',id)
            expected_children={surface} if container else {surface,'final-core'} if kind=='final' else {surface} if kind=='initial' else {surface,'node-label'} if kind=='decision' else {surface,'node-label','node-meta','component-icon'}
            if kind=='flow-final':expected_children={surface,'final-cross'}
            if kind=='comment':expected_children={surface,'node-label','comment-fold'}
            if kind=='pin':expected_children={surface}
            if caption:expected_children={surface,'caption-text'}
            if kind=='entity':
                expected_children={surface,'node-label','entity-heading','entity-focus','entity-divider','entity-key','entity-field','entity-field-focus','entity-type','entity-note'}
                count=lambda role:sum(cls(e)=={role} for e in g)
                fields=count('entity-field')+count('entity-field-focus')
                check(count('entity-heading')==1 and fields>0 and count('entity-type')==fields and count('entity-key')<=fields and count('entity-note')<=1 and count('entity-divider')==fields+count('entity-note') and count('entity-focus')==count('entity-field-focus'),'ENTITY_STRUCTURE',id)
            if classifier:
                expected_children={surface,'node-label','node-stereotype','node-member','node-member-focus','node-step','member-divider'}
                counts={role:sum(cls(e)=={role} for e in g) for role in expected_children}
                check(counts['node-stereotype']==1 and counts['node-step']<=1 and counts['node-member-focus']<=1 and counts['member-divider']==int(counts['node-member']+counts['node-member-focus']>0),'CLASSIFIER_STRUCTURE',id)
                check(all(cls(e) in ({surface,'classifier'},) or len(cls(e))==1 and next(iter(cls(e))) in expected_children-{surface} for e in g),'NODE_CHILD',id)
            if kind=='final':check(sum(cls(e)=={'final-core'} for e in g)==1,'FINAL_CORE',id)
            if kind=='flow-final':check(sum(cls(e)=={'final-cross'} for e in g)==2,'FLOW_FINAL_CROSS',id)
            if kind=='comment':check(sum(cls(e)=={'comment-fold'} for e in g)==2,'COMMENT_FOLD',id)
            check(all(cls(e)&expected_children for e in g),'NODE_CHILD',id)
        elif 'container-header' in classes:
            attrs(g,'class data-owner transform');check(len(classes)==3 and len(classes&themes)==1 and len(classes&{'header-'+v for k in ('container','partition') for v in C['types'][k]})==1,'HEADER_CLASS',owner);header_owners.append(owner)
            check(sum(cls(e) in ({'head'},{'laneLabel'}) for e in g)==1 and all(cls(e) in ({'head'},{'laneLabel'},{'meta'},{'component-icon'},{'uml-component-glyph'}) for e in g),'HEADER_CHILD',owner)
            check(sum(cls(e)=={'uml-component-glyph'} for e in g)==(3 if 'header-uml-component' in classes else 0),'COMPONENT_GLYPH',owner)
        elif 'diagram-edge' in classes:
            attrs(g,'id class data-source data-target data-kind data-branch-from data-join-to');base={'diagram-edge','flow-'+kind};check(kind in C['flows'] and base<=classes<=base|themes and len(classes&themes)<=1,'EDGE_CLASS',id)
            check(sum(cls(e)=={'edge-path'} for e in g)==1 and all(cls(e) in ({'edge-path'},{'guard'},{'edge-junction'},{'cardinality'}) for e in g),'EDGE_CHILD',id)
            cardinality=[e for e in g if cls(e)=={'cardinality'}];check(not cardinality or kind=='association' and len(cardinality)==2 and all(e.text in ('1','N','0..1','0..*','1..*') for e in cardinality),'CARDINALITY',id)
            check(sum(cls(e)=={'edge-junction'} for e in g)==int(bool(g.get('data-branch-from'))),'BRANCH_MARKER',id);edge_groups.append(g)
        elif 'diagram-range' in classes:
            attrs(g,'id class');check(len(classes)==2 and len(classes&themes)==1 and [cls(e) for e in g]==[{'range-rule'},{'range-caption'}],'RANGE_STRUCTURE',id)
        elif 'diagram-highlight' in classes:
            attrs(g,'id class');check(classes=={'diagram-highlight'} and [cls(e) for e in g]==[{'highlight-boundary'},{'highlight-label'}],'HIGHLIGHT_STRUCTURE',id)
        elif 'diagram-annotation' in classes:
            attrs(g,'id class data-owner');check(classes=={'diagram-annotation'} and len(g)==1 and g[0].get('class') in C['annotations'],'ANNOTATION',id);annotations.append(g)
        else:check(False,'GROUP_CLASS',classes)
        for e in g:
            t=tag(e);c=cls(e)
            if t=='rect':attrs(e,'class width height x y')
            elif t=='circle':attrs(e,'class cx cy r');check(c in ({'node-surface','initial'},{'node-surface','final-ring'},{'node-surface','flow-final'},{'final-core'}) or c=={'edge-junction'} and 'diagram-edge' in classes,'CIRCLE_CLASS',id)
            elif t=='polygon':attrs(e,'class points');check(c in ({'node-surface','decision'},{'node-surface','comment'}),'POLYGON_CLASS',id)
            elif t=='text':attrs(e,'class x y text-anchor');check(e.get('class') in ['head','laneLabel','node-label','node-meta','node-stereotype','node-member','node-member-focus','node-step','guard','meta','entity-key','entity-field','entity-field-focus','entity-type','entity-note','cardinality','caption-text','range-caption','highlight-label']+C['annotations'],'TEXT_CLASS',id)
            elif t=='use':attrs(e,'class href x y width height');check(c=={'component-icon'} and e.get('href','').removeprefix('#') in seen_icons and e.get('href','').startswith('#'),'ICON_REF',id)
            elif t=='line':attrs(e,'class x1 x2 y1 y2');check(c=={'member-divider'} and g.get('id') in groups and cls(g.find(NS+'rect'))=={'node-surface','classifier'} or c=={'final-cross'} and kind=='flow-final' or c=={'comment-fold'} and kind=='comment' or c=={'entity-divider'} and kind=='entity' or c=={'range-rule'} and 'diagram-range' in classes,'DIVIDER_CLASS',id)
            elif t=='path':
                attrs(e,'class d marker-end');flow=g.get('data-kind');expected_marker=flow if flow in marker_shapes else 'arrow';check(c=={'edge-path'} and e.get('marker-end') in (None,f'url(#{expected_marker})') and (e.get('marker-end') is None or expected_marker in marker_ids),'PATH_CLASS',id)
            else:check(False,'ELEMENT',t)
            check(len(e)==0,'NESTED_ELEMENT',t)
    check(paper==1,'PAPER_COUNT');check(sorted(header_owners)==sorted(k for k,g in groups.items() if 'diagram-container' in cls(g)),'HEADER_OWNER')
    allids=[e.get('id') for e in root.iter() if e.get('id')];check(len(allids)==len(set(allids)),'DUPLICATE_ID')
    for k,g in groups.items():check(not g.get('data-parent') or g.get('data-parent') in groups and 'diagram-container' in cls(groups[g.get('data-parent')]),'PARENT',k)
    edge_by_id={g.get('id'):g for g in edge_groups}
    for g in edge_groups:
        check(g.get('data-source') in groups and g.get('data-target') in groups,'EDGE_ENDPOINT',g.get('id'))
        if g.get('data-branch-from'):
            trunk=edge_by_id.get(g.get('data-branch-from'))
            check(trunk is not None and trunk is not g and not trunk.get('data-branch-from') and trunk.get('data-source')==g.get('data-source') and trunk.get('data-kind')==g.get('data-kind'),'BRANCH_SOURCE',g.get('id'))
        if g.get('data-join-to'):
            trunk=edge_by_id.get(g.get('data-join-to'));check(trunk is not None and trunk is not g and not trunk.get('data-join-to') and not g.get('data-branch-from') and trunk.get('data-target')==g.get('data-target'),'JOIN_TARGET',g.get('id'))
    for g in annotations:check(g.get('data-owner') in groups or g.get('data-owner') in {e.get('id') for e in edge_groups},'ANNOTATION_OWNER',g.get('id'))

MEASURE='''() => {
 const svg=document.querySelector('svg'), inv=svg.getScreenCTM().inverse();
 const point=(e,x,y)=>new DOMPoint(x,y).matrixTransform(e.getScreenCTM()).matrixTransform(inv);
 const box=e=>{const b=e.getBBox(), p=[point(e,b.x,b.y),point(e,b.x+b.width,b.y),point(e,b.x,b.y+b.height),point(e,b.x+b.width,b.y+b.height)];return [Math.min(...p.map(v=>v.x)),Math.min(...p.map(v=>v.y)),Math.max(...p.map(v=>v.x)),Math.max(...p.map(v=>v.y))]};
 const nodes=[...svg.querySelectorAll('.diagram-node,.diagram-container')].map(e=>({id:e.id,parent:e.dataset.parent,kind:e.dataset.kind,fit:e.classList.contains('layout-fit'),container:e.classList.contains('diagram-container'),style:e.querySelector('.node-surface,.container-surface').getAttribute('class').split(' ').at(-1),box:box(e.querySelector('.node-surface,.container-surface'))}));
 const texts=[...svg.querySelectorAll('text')].filter(e=>e.textContent.trim()).map(e=>({text:e.textContent,owner:e.parentElement.dataset.owner||e.parentElement.id,header:e.parentElement.classList.contains('container-header'),annotation:e.parentElement.classList.contains('diagram-annotation'),edge:e.parentElement.classList.contains('diagram-edge'),role:e.getAttribute('class'),font:parseFloat(getComputedStyle(e).fontSize),box:box(e)}));
 const ranges=[...svg.querySelectorAll('.diagram-range')].map(e=>({id:e.id,rule:box(e.querySelector('.range-rule')),box:box(e)}));
 const highlights=[...svg.querySelectorAll('.diagram-highlight')].map(e=>({id:e.id,box:box(e.querySelector('.highlight-boundary')),label:box(e.querySelector('.highlight-label'))}));
 const icons=[...svg.querySelectorAll('use,.uml-component-glyph')].map(e=>({owner:e.parentElement.dataset.owner||e.parentElement.id,box:box(e)}));
 const paths=[...svg.querySelectorAll('.diagram-edge')].map(g=>{const p=g.querySelector('path'),l=p.getTotalLength();return {id:g.id,source:g.dataset.source,target:g.dataset.target,kind:g.dataset.kind,branch:g.dataset.branchFrom,join:g.dataset.joinTo,junction:(()=>{const j=g.querySelector('.edge-junction');if(!j)return null;const c=point(j,j.cx.baseVal.value,j.cy.baseVal.value);return {point:[c.x,c.y],radius:j.r.baseVal.value}})(),points:Array.from({length:Math.max(2,Math.ceil(l/2)+1)},(_,i)=>{const q=p.getPointAtLength(l*i/(Math.max(2,Math.ceil(l/2)+1)-1)),v=point(p,q.x,q.y);return [v.x,v.y]})}});
 return {nodes,texts,icons,paths,ranges,highlights,view:[svg.viewBox.baseVal.x,svg.viewBox.baseVal.y,svg.viewBox.baseVal.x+svg.viewBox.baseVal.width,svg.viewBox.baseVal.y+svg.viewBox.baseVal.height]};
}'''

def rendered(page,svg):
    page.set_content('<style>body{margin:0}</style>'+svg);page.evaluate('document.fonts.ready');m=page.evaluate(MEASURE)
    # Read authoritative CSS independently, never the generated layout or renderer helpers.
    tok={k:float(v) for k,v in re.findall(r'--([\w-]+):\s*([\d.]+)px;',CSS)};pad=tok['padding'];top=pad+tok['header-icon']+tok['header-content-gap'];tol=C['paddingTolerance']
    ns={n['id']:n for n in m['nodes']};leaves=[n for n in ns.values() if not n['container']]
    def contains(b,a,margin=0):return b[0]+margin-tol<=a[0] and b[1]+margin-tol<=a[1] and b[2]-margin+tol>=a[2] and b[3]-margin+tol>=a[3]
    def overlap(a,b):return min(a[2],b[2])-max(a[0],b[0])>tol and min(a[3],b[3])-max(a[1],b[1])>tol
    def inside(p,b):return b[0]+tol<p[0]<b[2]-tol and b[1]+tol<p[1]<b[3]-tol
    checks=0
    for n in ns.values():
        b=n['box'];check(contains(m['view'],b),'VIEW_OVERFLOW',n['id'])
        if n['parent']:check(contains(ns[n['parent']]['box'],b,pad),'PARENT_PADDING',n['id'])
        children=[c['box'] for c in ns.values() if c['parent']==n['id']]
        if n['container'] and children:
            # Range captions inside a container occupy the declared shared caption track.
            for r in m['ranges']:
                if contains(b,r['box']):children.append([r['rule'][0],r['rule'][1],r['rule'][2],r['rule'][1]+tok['range-caption-height']])
            union=[min(c[0] for c in children),min(c[1] for c in children),max(c[2] for c in children),max(c[3] for c in children)]
            actual=[union[0]-b[0],union[1]-b[1],b[2]-union[2],b[3]-union[3]];expected=[pad,top+(tok['header-icon'] if n['style']=='uml-component' else 0),pad,pad+(tok['height-caption']+tok['header-content-gap'] if n['style']=='part-group' else 0)]
            check(all(a>=e-tol for a,e in zip(actual,expected)),'CONTENT_PADDING',f'{n["id"]}: {actual}')
            if n['fit']:check(all(abs(a-e)<=tol for a,e in zip(actual,expected)),'FIT_PADDING',f'{n["id"]}: {actual} != {expected}')
            checks+=1
    for r in m['ranges']:check(contains(m['view'],r['box']) and r['rule'][2]>r['rule'][0],'RANGE_BOUNDS',r['id'])
    for h in m['highlights']:check(contains(m['view'],h['box']) and contains(h['box'],h['label']),'HIGHLIGHT_BOUNDS',h['id'])
    for i,n in enumerate(leaves):
        for q in leaves[i+1:]:check(not overlap(n['box'],q['box']),'NODE_OVERLAP',f'{n["id"]}/{q["id"]}')
    for i,t in enumerate(m['texts']):
        check(contains(m['view'],t['box']),'TEXT_VIEW',t['text'])
        role=t['role'].split()[0];font_token={'head':'font-header','laneLabel':'font-header','node-label':'font-node','node-meta':'font-meta','node-stereotype':'font-meta','node-member':'font-meta','node-member-focus':'font-meta','node-step':'font-edge','meta':'font-meta','guard':'font-edge','endLabel':'font-edge','edgeText':'font-edge','entity-key':'font-meta','entity-field':'font-meta','entity-field-focus':'font-meta','entity-type':'font-meta','entity-note':'font-meta','cardinality':'font-meta','caption-text':'font-edge','range-caption':'font-edge','highlight-label':'font-edge'}[role]
        check(abs(t['font']-tok[font_token])<.1,'FONT_ROLE',t['text'])
        if not t['annotation'] and t['owner'] in ns:
            b=ns[t['owner']]['box'];check(contains(b,t['box']),'TEXT_CLIP',t['text'])
            if ns[t['owner']]['kind'] in ('component','action','entity','object'):
                check(t['box'][0]>=b[0]+tok['node-padding']-tol and t['box'][2]<=b[2]-tok['node-padding']+tol,'NODE_CONTENT_PADDING',t['text'])
        if t['annotation'] and t['owner'] in ns and ns[t['owner']]['parent']:
            check(contains(ns[ns[t['owner']]['parent']]['box'],t['box']),'ANNOTATION_CLIP',t['text'])
        for q in m['texts'][i+1:]:check(not overlap(t['box'],q['box']),'TEXT_OVERLAP',f'{t["text"]}/{q["text"]}')
    for i in m['icons']:
        check(i['owner'] in ns and contains(ns[i['owner']]['box'],i['box']),'ICON_CLIP',i['owner'])
        for t in m['texts']:
            if i['owner']==t['owner'] and not t['annotation']:check(not overlap(i['box'],t['box']),'ICON_TEXT_OVERLAP',t['text'])
    paths={e['id']:e for e in m['paths']}
    branch_count=0
    for e in m['paths']:
        endpoints=[]
        if e.get('join'):
            branch_count+=1;end=e['points'][-1];trunk=paths[e['join']]['points']
            distance=lambda a,b:sum((x-y)**2 for x,y in zip(a,b))**.5
            check(min((distance(end,p) for p in trunk[1:-1]),default=float('inf'))<=tol+.01,'JOIN_CONNECTION',e['id'])
        else:endpoints.append((e['points'][-1],e['target']))
        if e.get('branch'):
            branch_count+=1;start=e['points'][0];trunk=paths[e['branch']]['points'];junction=e['junction']
            distance=lambda a,b:sum((x-y)**2 for x,y in zip(a,b))**.5
            check(min((distance(start,p) for p in trunk[1:-1]),default=float('inf'))<=tol+.01,'BRANCH_CONNECTION',e['id'])
            check(distance(start,junction['point'])<=tol and abs(junction['radius']-tok['junction-radius'])<.01,'BRANCH_MARKER_POSITION',e['id'])
        else:endpoints.append((e['points'][0],e['source']))
        for p,id in endpoints:
            a,b,c,d=ns[id]['box'];check(a-tol<=p[0]<=c+tol and b-tol<=p[1]<=d+tol and min(abs(p[0]-a),abs(p[0]-c),abs(p[1]-b),abs(p[1]-d))<=tol,'PORT',f'{e["id"]}/{id}')
        for n in leaves:
            if n['id'] not in (e['source'],e['target']):check(not any(inside(p,n['box']) for p in e['points']),'EDGE_NODE',f'{e["id"]}/{n["id"]}')
        for t in m['texts']:
            if not t['header'] and t['owner'] not in (e['id'],e['source'],e['target']):check(not any(inside(p,t['box']) for p in e['points']),'EDGE_TEXT',f'{e["id"]}/{t["text"]}')
    return {'containers':checks,'ports':len(m['paths'])*2-branch_count,'junctions':branch_count,'texts':len(m['texts']),'nodes':len(ns)}

class Images(HTMLParser):
    def __init__(self):super().__init__();self.svg=set()
    def handle_starttag(self,tag,attrs):
        s=dict(attrs).get('src','')
        if tag=='img' and s.endswith('.svg'):self.svg.add(s)

def inventory(base):
    definitions=[json.loads(p.read_text()) for p in sorted((ROOT/'diagrams/definitions').glob('*.json'))];assets=[m['asset'] for m in definitions];check(len(assets)==len(set(assets)) and all(re.fullmatch(r'assets/[\w-]+\.svg',a) for a in assets),'MANAGED_ASSETS')
    if (ROOT/'index.html').exists():
        parser=Images();parser.feed((ROOT/'index.html').read_text());legacy=set(json.loads((ROOT/'guard/legacy-diagrams.json').read_text()))
        check(not set(assets)&legacy and parser.svg==set(assets)|legacy,'INVENTORY',str(parser.svg-(set(assets)|legacy)))
        if base and set(base)!={'0'}:
            r=subprocess.run(['git','-C',str(ROOT),'show',base+':guard/legacy-diagrams.json'],capture_output=True,text=True)
            if r.returncode==0:check(legacy<=set(json.loads(r.stdout)),'LEGACY_GROWTH')
            else:
                r=subprocess.run(['git','-C',str(ROOT),'show',base+':index.html'],capture_output=True,text=True,check=True);old=Images();old.feed(r.stdout);check(legacy<=old.svg,'LEGACY_BOOTSTRAP')
    return assets

def self_test(svg,page=None):
    def label(r):return next(e for e in r.iter() if e.get('class')=='node-label')
    mutations=[
        ('CLASS',lambda r:label(r).set('class','custom-label'),{'LABEL','NODE_CHILD'}),
        ('INLINE',lambda r:label(r).set('style','font-size:3px'),{'ATTR'}),
        ('MISSING',lambda r:label(r).attrib.pop('class'),{'LABEL','NODE_CHILD'}),
        ('PRESENTATION',lambda r:label(r).set('fill','red'),{'ATTR'}),
        ('TOKEN',lambda r:label(r).set('style','--font-node:4px'),{'ATTR'}),
        ('CSS',lambda r:setattr(r.find('.//'+NS+'style'),'text',CSS+'\n.fake{fill:red}'),{'CSS_SOURCE'}),
        ('EXTRA_STYLE',lambda r:ET.SubElement(r,NS+'style'),{'CSS_SOURCE'})
    ]
    if page:
        page.set_content(svg);page.evaluate('document.fonts.ready')
        target=page.evaluate("""() => {const e=[...document.querySelectorAll('.kind-component > .node-label,.kind-action > .node-label,.kind-entity > .node-label,.kind-object > .node-label')].find(e=>e.textContent.trim()&&e.getBBox().width>24), b=e.getBBox();return {id:e.parentElement.id,x:2+(e.getAttribute('text-anchor')==='middle'?b.width/2:0)} }""")
        def padding(r):next(e for e in next(g for g in r if g.get('id')==target['id']) if e.get('class')=='node-label').set('x',str(target['x']))
        root=ET.fromstring(svg)
        if any('container-surface' in e.get('class','') for e in root.iter()):mutations.append(('PARENT',lambda r:next(e for e in r.iter() if 'container-surface' in e.get('class','')).set('width','20'),{'PARENT_PADDING','CONTENT_PADDING'}))
        mutations += [('PADDING_WITHOUT_OVERFLOW',padding,{'NODE_CONTENT_PADDING'}),('PORT',lambda r:next(e for e in r.iter() if e.get('class')=='edge-path').set('d','M 0 0 L 1 1'),{'PORT'})]
        joined=next((g for g in root if g.get('data-join-to')),None)
        if joined is not None:
            join_id=joined.get('id')
            def disconnect_join(r):
                path=next(g for g in r if g.get('id')==join_id).find(NS+'path');d=path.get('d').split();d[-1]=str(float(d[-1])+12);path.set('d',' '.join(d))
            mutations.append(('JOIN_DISCONNECT',disconnect_join,{'JOIN_CONNECTION'}))
        branch=next((g for g in root if g.get('data-branch-from')),None)
        if branch is not None:
            branch_id=branch.get('id')
            trunk_top=page.evaluate('(id)=>document.getElementById(id).querySelector("path").getBBox().y',branch.get('data-branch-from'))
            def disconnect(r):
                g=next(g for g in r if g.get('id')==branch_id);path=g.find(NS+'path');d=path.get('d').split();d[2]=str(trunk_top-8);path.set('d',' '.join(d))
            def move_junction(r):
                j=next(g for g in r if g.get('id')==branch_id).find(NS+'circle');j.set('cy',str(float(j.get('cy'))+8))
            mutations.extend([('BRANCH_DISCONNECT',disconnect,{'BRANCH_CONNECTION'}),('BRANCH_DOT_SHIFT',move_junction,{'BRANCH_MARKER_POSITION'})])
        fit=next((g for g in root if 'layout-fit' in g.get('class','') and any(c.get('data-parent')==g.get('id') for c in root) and all(c.find(NS+'rect') is not None and float(c.find(NS+'rect').get('width'))>24 for c in root if c.get('data-parent')==g.get('id'))),None)
        if fit is not None:
            id=fit.get('id')
            def slack(r):
                for g in r:
                    if g.get('data-parent')==id:
                        surface=g.find(NS+'rect');surface.set('width',str(float(surface.get('width'))-12))
            mutations.append(('FIT_EXTRA_SPACE',slack,{'FIT_PADDING'}))
    for name,mutate,expected in mutations:
        r=ET.fromstring(svg);mutate(r);s=ET.tostring(r,encoding='unicode')
        try:static(s);rendered(page,s) if page else None
        except ValueError as exc:
            check(str(exc).split(':',1)[0] in expected,'MUTATION_WRONG_REASON',f'{name}: {exc}')
            print('REJECTED',name,str(exc)[:160]);continue
        raise ValueError('mutation passed: '+name)

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--base-sha');ap.add_argument('--render',action='store_true');ap.add_argument('--self-test',action='store_true');a=ap.parse_args();assets=inventory(a.base_sha)
    if a.render:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as p:
            chrome=next((shutil.which(v) for v in ('google-chrome','google-chrome-stable','chromium','chromium-browser') if shutil.which(v)),None);b=p.chromium.launch(executable_path=chrome,args=['--no-sandbox']);page=b.new_page(viewport={'width':2200,'height':1400})
            for asset in assets:
                svg=(ROOT/asset).read_text();static(svg);print('PASS',asset,rendered(page,svg));self_test(svg,page) if a.self_test else None
            b.close()
    else:
        for asset in assets:
            svg=(ROOT/asset).read_text();static(svg);print('PASS',asset);self_test(svg) if a.self_test else None
if __name__=='__main__':main()
