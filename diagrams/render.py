"""Manual row/column declarations -> browser CSS layout -> standalone SVG.
No diagram-specific renderer branches or absolute node coordinates in definitions.
"""
import argparse, json, re, shutil, xml.etree.ElementTree as ET
from pathlib import Path
from html import escape
from playwright.sync_api import sync_playwright

P=Path(__file__).resolve().parent
NS='http://www.w3.org/2000/svg'
ET.register_namespace('',NS)
CSS=(P/'diagram.css').read_text()
CONTRACT=json.loads((P/'contract.json').read_text())
ICONS={e.get('id'):ET.tostring(e,encoding='unicode') for e in ET.parse(P/'icons/tabler-symbols.svg').getroot()}

def require(ok,message):
    if not ok: raise ValueError(message)

def keys(obj,allowed):
    require(isinstance(obj,dict) and set(obj)<=set(allowed.split()),f'unknown fields: {obj}')

def validate(m):
    keys(m,'id title asset nodes edges annotations layout')
    require(re.fullmatch(r'assets/[\w-]+\.svg',m['asset']), 'asset path')
    nodes={n['id']:n for n in m['nodes']}; edges={e['id']:e for e in m['edges']}
    require(len(nodes)==len(m['nodes']) and len(edges)==len(m['edges']) and not set(nodes)&set(edges),'duplicate id')
    for n in nodes.values():
        keys(n,'id kind style theme label meta icon parent size members step focusMember')
        if n['style']=='classifier':
            require(n['kind']=='component' and n.get('size')=='classifier' and bool(n.get('meta')) and all(isinstance(v,str) and v for v in n.get('members',[])) and isinstance(n.get('members',[]),list),'classifier content')
            require(n.get('step') is None or type(n['step']) is int and n['step']>0,'classifier step')
            require('focusMember' not in n or type(n['focusMember']) is int and 0<=n['focusMember']<len(n.get('members',[])),'classifier emphasized member')
        else:require('members' not in n and 'step' not in n and 'focusMember' not in n and ('\n' not in n['label'] or n['kind'] in ('action','decision','object','comment')),'node content')
        require(re.fullmatch(r'[\w-]+',n['id']) and n['style'] in CONTRACT['types'].get(n['kind'],[]) and n.get('theme','neutral') in CONTRACT['themes'],'node type/theme')
        require(not n.get('icon') or n['icon'] in ICONS,'icon')
        require(n.get('parent') is None or n['parent'] in nodes,'parent')
        if n['kind'] not in ('container','partition'): require(n.get('size') in CONTRACT['typeSizes'][n['kind']],'size')
    for e in edges.values():
        keys(e,'id source target flow arrow label sourceSide targetSide sourceOffset targetOffset curve route branchFrom branchAt')
        require(re.fullmatch(r'[\w-]+',e['id']) and e['source'] in nodes and e['target'] in nodes and e['flow'] in CONTRACT['flows'] and type(e['arrow']) is bool,'edge')
        require(e['sourceSide'] in CONTRACT['sides'] and e['targetSide'] in CONTRACT['sides'] and e['route'] in CONTRACT['route'],'route')
        for f in ('sourceOffset','targetOffset'):
            require(type(e.get(f,0)) in (int,float),'offset')
        if e['route']=='curve': require(len(e['curve'])==2 and all(len(v)==2 and all(type(q) in (int,float) for q in v) for v in e['curve']),'curve')
        if 'branchFrom' in e:
            trunk=edges.get(e['branchFrom'])
            require(trunk is not None and trunk is not e and 'branchFrom' not in trunk and trunk['route'] in ('line','curve') and all(trunk.get(k,0)==e.get(k,0) for k in ('source','sourceSide','flow')),'shared branch source')
            require(e['route']=='curve' and type(e.get('branchAt')) in (int,float) and 0<e['branchAt']<1,'shared branch position')
        else:require('branchAt' not in e,'branch position without trunk')
    for a in m['annotations']:
        keys(a,'id owner text className position')
        require(re.fullmatch(r'[\w-]+',a['id']) and a['owner'] in nodes.keys()|edges.keys() and a['className'] in CONTRACT['annotations'] and a['position'] in ('above','below','right'),'annotation')
    seen=[]
    def visit(item,ancestors=()):
        if isinstance(item,str): item={'node':item}
        if 'node' in item:
            keys(item,'node content stretch inset slotSize')
            id=item['node']; require(id in nodes,'unknown node');seen.append(id)
            container=nodes[id]['kind'] in ('container','partition')
            require(('content' in item)==container,'container content')
            require(type(item.get('stretch',False)) is bool and item.get('inset') in (None,'inner','outer') and item.get('slotSize','action') in CONTRACT['sizes'],'layout variant')
            require(nparent in ancestors if (nparent:=nodes[id].get('parent')) else not ancestors,'parent must be a layout ancestor')
            if container: visit(item['content'],(*ancestors,id))
        elif 'slot' in item:
            keys(item,'slot');require(item['slot'] in CONTRACT['sizes'],'slot')
        else:
            keys(item,'layout items align gap flow branch track')
            require('track' not in item or item['layout']=='row' and item['track'] in CONTRACT['tracks'],'row track')
            require(item['layout'] in ('row','column') and item.get('align','center') in CONTRACT['align'] and item.get('gap','normal') in CONTRACT['gap'] and all(type(item.get(k,False)) is bool for k in ('flow','branch')),'layout')
            for child in item['items']:visit(child,ancestors)
    visit(m['layout']);require(sorted(seen)==sorted(nodes),'layout must contain each node once')
    return nodes,edges

def measure(page,m,nodes):
    def element(item):
        if isinstance(item,str):item={'node':item}
        if 'slot' in item:return f'<div class="layout-spacer slot-{item["slot"]}"></div>'
        if 'node' not in item:
            cl=['layout-'+item['layout']]
            if item.get('align','center')!='center':cl.append('align-'+item['align'])
            if item.get('gap','normal')!='normal':cl.append('gap-'+item['gap'])
            if item.get('flow'):cl.append('layout-flow')
            if item.get('branch'):cl.append('layout-branch')
            if item.get('track'):cl.append('track-'+item['track'])
            return f'<div class="{" ".join(cl)}">'+''.join(element(c) for c in item['items'])+'</div>'
        n=nodes[item['node']];id=n['id'];label='<br>'.join(escape(v) for v in n['label'].split('\n'));meta=escape(n.get('meta',''));icon=n.get('icon')
        if 'content' in item:
            return f'<div data-box="{id}" class="layout-container{" layout-stretch" if item.get("stretch") else ""}"><div class="layout-header" data-head="{id}">'+('<span class="header-slot"></span>' if icon else '')+f'<span>{label}</span>'+ (f'<span class="header-detail">{meta}</span>' if meta else '')+'</div>'+element(item['content'])+'</div>'
        cl='layout-cell'+(' align-inset' if item.get('inset')=='outer' else ' layout-inset-inner' if item.get('inset')=='inner' else '')+(' slot-'+item['slotSize'] if 'slotSize' in item else '')
        if n['style']=='classifier':
            head=f'<div class="classifier-stereotype"><span>{meta}</span>'+ (f'<span class="step">{n["step"]}</span>' if 'step' in n else '')+'</div>'
            name='<div class="classifier-name">' + '<br>'.join(escape(v) for v in n['label'].splitlines()) + '</div>'
            members='<div class="classifier-members">'+'<br>'.join(escape(v) for v in n.get('members',[]))+'</div>' if n.get('members') else ''
            return f'<div class="{cl}"><div data-box="{id}" class="layout-node size-classifier">{head}{name}{members}</div></div>'
        return f'<div class="{cl}"><div></div><div data-box="{id}" class="layout-node size-{n["size"]}">'+('<span class="icon-slot"></span>' if icon else '')+f'<span class="label-stack"><span>{label}</span>'+ (f'<span class="detail">{meta}</span>' if meta else '')+'</span></div><div></div></div>'
    page.set_content('<style>'+CSS+'</style><body class="diagram-measure"><div class="layout-root" id="measure-root">'+element(m['layout'])+'</div>');page.evaluate('document.fonts.ready')
    return page.evaluate('''() => { const root=document.querySelector('#measure-root').getBoundingClientRect(); const box=e=>{const r=e.getBoundingClientRect(); return [r.x-root.x,r.y-root.y,r.width,r.height].map(v=>Math.round(v*100)/100)};return {canvas:[Math.ceil(root.width),Math.ceil(root.height)],nodes:Object.fromEntries([...document.querySelectorAll('[data-box]')].map(e=>[e.dataset.box,box(e)])),tokens:Object.fromEntries([...getComputedStyle(document.documentElement)].filter(k=>k.startsWith('--')).map(k=>[k,getComputedStyle(document.documentElement).getPropertyValue(k).trim()]))} }''')

def render(page,m):
    nodes,edges=validate(m); measured=measure(page,m,nodes); boxes=measured['nodes'];w,h=measured['canvas'];T=measured['tokens'];px=lambda k:float(T['--'+k].removesuffix('px'))
    pad=px('padding');np=px('node-padding');hi=px('header-icon');ic=px('node-icon');hg=px('header-gap');ig=px('icon-gap')
    def text(s,x,y,cl,anchor='start'):return f'<text class="{cl}" x="{x:g}" y="{y:g}" text-anchor="{anchor}">{escape(s)}</text>'
    def icon(s,x,y,k):return f'<use class="component-icon" href="#{s}" x="{x:g}" y="{y:g}" width="{k:g}" height="{k:g}"/>' if s else ''
    def port(b,side,offset=0):
        x,y,w,h=b;return {'left':(x,y+h/2+offset),'right':(x+w,y+h/2+offset),'top':(x+w/2+offset,y),'bottom':(x+w/2+offset,y+h)}[side]
    def pt(q):return ' '.join(f'{v:g}' for v in q)
    out=[f'<svg xmlns="{NS}" width="{w}" height="{h}" viewBox="0 0 {w} {h}" role="img" aria-label="{escape(m["title"])}"><!-- Tabler Icons, MIT License. See diagrams/icons/LICENSE. --><defs><style>{CSS}</style><marker id="arrow" viewBox="0 0 10 8" refX="10" refY="4" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="M0 0L10 4L0 8z" class="arrow-marker"/></marker>'+''.join(ICONS[k] for k in sorted({n['icon'] for n in nodes.values() if n.get('icon')}))+'</defs>',f'<rect class="diagram-paper" width="{w}" height="{h}"/>']
    marker_shapes={'dependency':('M1 1L10 4L1 7','uml-dependency-marker'),'realization':('M1 1L10 4L1 7Z','uml-realization-marker'),'mediated':('M1 1L10 4L1 7','uml-mediated-marker')}
    for flow in sorted({e['flow'] for e in edges.values()} & marker_shapes.keys()):
        d,cl=marker_shapes[flow]; marker=f'<marker id="{flow}" viewBox="0 0 10 8" refX="10" refY="4" markerWidth="10" markerHeight="8" markerUnits="userSpaceOnUse" orient="auto"><path d="{d}" class="{cl}"/></marker>'
        out[0]=out[0].replace('</defs>',marker+'</defs>')
    headers=[];leaves=[];edge_label_points={}
    # Preserve explicit grouping and paint order: parent first, edges, headers, leaves.
    containers=[n for n in nodes.values() if n['kind'] in ('container','partition')]
    def depth(n):return 1+depth(nodes[n['parent']]) if n.get('parent') else 0
    for n in sorted(containers,key=depth)+[n for n in nodes.values() if n not in containers]:
        id=n['id'];x,y,bw,bh=boxes[id];kind=n['kind'];style=n['style'];theme=n.get('theme','neutral');label=n['label'];meta=n.get('meta','');ii=n.get('icon','');is_container=n in containers
        cl='diagram-container' if is_container else 'diagram-node';parent=n.get('parent') or ''
        # Determine fit/stretch from the actual declared layout item (not the generated bounds).
        def layout_item(obj):
            if isinstance(obj,str):return {'node':obj} if obj==id else None
            if obj.get('node')==id:return obj
            for child in ([obj['content']] if 'content' in obj else obj.get('items',[])):
                found=layout_item(child)
                if found:return found
            return None
        spec=layout_item(m['layout']);mode='stretch' if spec.get('stretch') else 'fit'
        q=[f'<g id="{id}" class="{cl} kind-{kind} theme-{theme}'+(f' layout-{mode}' if is_container else '')+f'" data-kind="{kind}" data-parent="{parent}" transform="translate({x:g} {y:g})">']
        if is_container:
            q.append(f'<rect class="container-surface {style}" width="{bw:g}" height="{bh:g}"/>')
            header=f'<g class="container-header header-{style} theme-{theme}" data-owner="{id}" transform="translate({x:g} {y:g})">'+icon(ii,pad,pad,hi)+text(label,pad+(hi+hg if ii else 0),pad+hi-4,'laneLabel' if kind=='partition' else 'head')
            if meta:header+=text(meta,pad+hi+hg+px('size-resource')/3,pad+hi-5,'meta')
            headers.append(header+'</g>')
        elif style=='classifier':
            q.append(f'<rect class="node-surface classifier" width="{bw:g}" height="{bh:g}"/>')
            y0=np+px('font-meta')
            q.append(text(meta,np,y0,'node-stereotype'))
            if 'step' in n:q.append(text(str(n['step']),bw-np,y0,'node-step','end'))
            y0=np+px('classifier-detail-line')+px('classifier-gap')+px('font-node')
            for line in label.splitlines():
                q.append(text(line,np,y0,'node-label'));y0+=px('classifier-line')
            if n.get('members'):
                divider=np+px('classifier-detail-line')+px('classifier-gap')+len(label.splitlines())*px('classifier-line')+px('classifier-gap')
                q.append(f'<line class="member-divider" x1="0" x2="{bw:g}" y1="{divider:g}" y2="{divider:g}"/>')
                for i,line in enumerate(n['members']):q.append(text(line,np,divider+1+px('classifier-gap')+px('font-meta')+i*px('classifier-detail-line'),'node-member-focus' if i==n.get('focusMember') else 'node-member'))
        elif kind in ('initial','final','flow-final'):
            q.append(f'<circle class="node-surface {"initial" if kind=="initial" else "flow-final" if kind=="flow-final" else "final-ring"}" cx="{bw/2:g}" cy="{bh/2:g}" r="{min(bw,bh)/2:g}"/>')
            if kind=='flow-final':
                r=min(bw,bh)/4
                for sign in (1,-1):q.append(f'<line class="final-cross" x1="{bw/2-r:g}" y1="{bh/2-sign*r:g}" x2="{bw/2+r:g}" y2="{bh/2+sign*r:g}"/>')
            if kind=='final':q.append(f'<circle class="final-core" cx="{bw/2:g}" cy="{bh/2:g}" r="{min(bw,bh)*.3:g}"/>')
        elif kind=='decision':
            q.append(f'<polygon class="node-surface decision" points="0,{bh/2:g} {bw/2:g},0 {bw:g},{bh/2:g} {bw/2:g},{bh:g}"/>')
            lines=label.splitlines()
            for i,line in enumerate(lines):q.append(text(line,bw/2,bh/2+6+(i-(len(lines)-1)/2)*px('activity-line'),'node-label','middle'))
        elif kind=='pin':q.append(f'<rect class="node-surface pin" width="{bw:g}" height="{bh:g}"/>')
        elif kind=='comment':
            fold=px('size-pin')
            q.append(f'<polygon class="node-surface comment" points="0,0 {bw-fold:g},0 {bw:g},{fold:g} {bw:g},{bh:g} 0,{bh:g}"/>')
            q.append(f'<line class="comment-fold" x1="{bw-fold:g}" y1="0" x2="{bw-fold:g}" y2="{fold:g}"/><line class="comment-fold" x1="{bw-fold:g}" y1="{fold:g}" x2="{bw:g}" y2="{fold:g}"/>')
            lines=label.splitlines()
            for i,line in enumerate(lines):q.append(text(line,bw/2,bh/2+6+(i-(len(lines)-1)/2)*px('activity-line'),'node-label','middle'))
        else:
            q.append(f'<rect class="node-surface {style}" width="{bw:g}" height="{bh:g}"/>');q.append(icon(ii,np,bh/2-ic/2,ic))
            left=n['size'] in ('component','endpoint','resource') or bool(ii)
            tx=np+(ic+ig if ii else 0) if left else bw/2
            lines=label.splitlines()
            for i,line in enumerate(lines):q.append(text(line,tx,bh/2+(-7 if meta else 6)+(i-(len(lines)-1)/2)*px('activity-line'),'node-label','start' if left else 'middle'))
            if meta:q.append(text(meta,tx,bh/2+21,'node-meta'))
        q.append('</g>');(out if is_container else leaves).append(''.join(q))
    for e in sorted(edges.values(),key=lambda edge:'branchFrom' in edge):
        s=port(boxes[e['source']],e['sourceSide'],e.get('sourceOffset',0));t=port(boxes[e['target']],e['targetSide'],e.get('targetOffset',0))
        branch=e.get('branchFrom')
        if branch:
            trunk=edges[branch];a=port(boxes[trunk['source']],trunk['sourceSide'],trunk.get('sourceOffset',0));b=port(boxes[trunk['target']],trunk['targetSide'],trunk.get('targetOffset',0));u=e['branchAt'];v=1-u
            if trunk['route']=='line':s=tuple(v*a[i]+u*b[i] for i in range(2))
            else:
                c,d=trunk['curve'];s=tuple(v**3*a[i]+3*v*v*u*(a[i]+c[i])+3*v*u*u*(b[i]+d[i])+u**3*b[i] for i in range(2))
        sx,sy=s;tx,ty=t
        lx,ly=(sx+tx)/2,(sy+ty)/2;route=e['route']
        if route=='curve':
            a,b=e['curve'];d=f'M {pt(s)} C {pt((sx+a[0],sy+a[1]))} {pt((tx+b[0],ty+b[1]))} {pt(t)}'
        elif route=='orthogonal':
            if e['sourceSide'] in ('left','right'):
                if e['sourceSide']==e['targetSide']:
                    lx=min(sx,tx)-pad-hg if e['sourceSide']=='left' else max(sx,tx)+pad+hg
                d=f'M {pt(s)} H {lx:g} V {ty:g} H {tx:g}'
            else:d=f'M {pt(s)} V {ly:g} H {tx:g} V {ty:g}'
        elif route=='approach':
            ly=ty+(-pad if e['targetSide']=='top' else pad);d=f'M {pt(s)} V {ly:g} H {tx:g} V {ty:g}'
        elif route=='return':
            y=ty-px('height-caption')-pad;r=min(px('gap-route'),abs(sx-tx)/4,max(8,(y-sy)/2));d=f'M {pt(s)} C {sx:g} {y:g} {sx-r:g} {y:g} {sx-r*2:g} {y:g} L {tx+r*2:g} {y:g} C {tx+r:g} {y:g} {tx:g} {y:g} {pt(t)}';ly=y
        elif route=='elbow':
            r=min(px('padding'),(ty-sy)/2,(tx-sx)/2);d=f'M {pt(s)} L {sx:g} {ty-r:g} Q {sx:g} {ty:g} {sx+r:g} {ty:g} L {pt(t)}';ly=ty
        else:d=f'M {pt(s)} L {pt(t)}'
        branch_attr=f' data-branch-from="{branch}"' if branch else ''
        out.append(f'<g id="{e["id"]}" class="diagram-edge flow-{e["flow"]}" data-source="{e["source"]}" data-target="{e["target"]}" data-kind="{e["flow"]}"{branch_attr}><path class="edge-path" d="{d}"'+(f' marker-end="url(#{e["flow"] if e["flow"] in marker_shapes else "arrow"})"' if e['arrow'] else '')+'/>')
        if branch:out.append(f'<circle class="edge-junction" cx="{sx:g}" cy="{sy:g}" r="{px("junction-radius"):g}"/>')
        if e.get('label'):
            if abs(sx-tx)<1:out.append(text(e['label'],lx+12,ly+5,'guard'))
            else:out.append(text(e['label'],lx,ly-11,'guard','middle'))
        edge_label_points[e['id']]=(lx,ly)
        out.append('</g>')
    out.extend(headers);out.extend(leaves)
    for a in m['annotations']:
        owner=a['owner'];pos=a['position'];anchor='middle';cl=a['className']
        if owner in boxes:
            x,y,bw,bh=boxes[owner];anchor='start' if cl.startswith('edgeText') else 'middle';xx=x if anchor=='start' else x+bw/2;yy=y-10 if pos=='above' else y+bh+19
        else:
            xx,yy=edge_label_points[owner];xx+=10;yy+=5;anchor='start'
        out.append(f'<g id="{a["id"]}" class="diagram-annotation" data-owner="{owner}">'+text(a['text'],xx,yy,cl,anchor)+'</g>')
    return '\n'.join(out+['</svg>'])+'\n'

def main():
    ap=argparse.ArgumentParser();ap.add_argument('--check',action='store_true');ap.add_argument('--preview-dir');a=ap.parse_args()
    with sync_playwright() as p:
        chrome=next((shutil.which(v) for v in ('google-chrome','google-chrome-stable','chromium','chromium-browser') if shutil.which(v)),None)
        browser=p.chromium.launch(executable_path=chrome,args=['--no-sandbox']);page=browser.new_page(viewport={'width':2200,'height':1400})
        for path in sorted((P/'definitions').glob('*.json')):
            m=json.loads(path.read_text());svg=render(page,m);dest=P.parent/m['asset']
            if a.check:require(dest.read_text()==svg,f'{dest}: regenerated SVG differs')
            else:dest.write_text(svg)
            if a.preview_dir:
                target=Path(a.preview_dir);target.mkdir(parents=True,exist_ok=True);page.set_content('<style>body{margin:0}</style>'+svg);page.evaluate('document.fonts.ready');page.locator('svg').screenshot(path=str(target/(m['id']+'.png')))
            print('OK',dest.name)
        browser.close()
if __name__=='__main__':main()
