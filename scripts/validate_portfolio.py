#!/usr/bin/env python3
from __future__ import annotations

import argparse
import copy
import hashlib
import json
import re
import sys
from pathlib import Path
from xml.etree import ElementTree as ET

STYLE_ATTRS = {
    'style','class','fill','stroke','stroke-width','stroke-linecap','stroke-linejoin',
    'stroke-dasharray','stroke-dashoffset','fill-opacity','stroke-opacity','opacity',
    'color','font-family','font-size','font-weight','font-style','text-decoration',
    'paint-order','vector-effect','shape-rendering','text-rendering'
}

def qname(name: str) -> str:
    return name.split('}', 1)[-1]

def norm_text(value: str | None) -> str:
    return re.sub(r'\s+', ' ', value or '').strip()

def structure_records(root: ET.Element) -> list[dict]:
    out: list[dict] = []
    def walk(node: ET.Element, path: str) -> None:
        attrs = []
        for key, value in sorted(node.attrib.items(), key=lambda item: qname(item[0])):
            short = qname(key)
            if short in STYLE_ATTRS:
                continue
            attrs.append((short, value))
        out.append({'path': path, 'tag': qname(node.tag), 'attrs': attrs, 'text': norm_text(node.text)})
        for index, child in enumerate(list(node)):
            walk(child, f'{path}/{index}')
    walk(root, '0')
    return out

def structure_digest(root: ET.Element) -> str:
    payload = json.dumps(structure_records(root), ensure_ascii=False, sort_keys=True, separators=(',', ':')).encode('utf-8')
    return hashlib.sha256(payload).hexdigest()

def svg_stats(path: Path) -> dict:
    root = ET.parse(path).getroot()
    records = structure_records(root)
    return {
        'structure_sha256': structure_digest(root),
        'element_count': len(records),
        'image_count': sum(1 for record in records if record['tag'] == 'image'),
        'viewBox': root.attrib.get('viewBox'),
    }

def page4_asset(index_html: str) -> tuple[str | None, str | None]:
    section = re.search(r'<section[^>]*data-page=["\']4["\'][\s\S]*?</section>', index_html)
    if not section:
        return None, None
    figure = re.search(r'<figure\b([^>]*)>[\s\S]*?<img\b[^>]*\bsrc=["\']([^"\']+)["\']', section.group(0))
    if not figure:
        return None, None
    class_match = re.search(r'\bclass=["\']([^"\']+)["\']', figure.group(1))
    return figure.group(2), class_match.group(1) if class_match else None

def validate(root_dir: Path) -> list[str]:
    errors: list[str] = []
    config = json.loads((root_dir / 'portfolio-guard.json').read_text(encoding='utf-8'))
    spec = config['page4']
    active_asset = spec['active_asset']
    asset_path = root_dir / active_asset
    if not asset_path.exists():
        return [f'보호 도식이 없습니다: {active_asset}']

    index = (root_dir / 'index.html').read_text(encoding='utf-8')
    actual_src, actual_class = page4_asset(index)
    if actual_src != active_asset:
        errors.append(f'4쪽 도식 참조가 보호 자산과 다릅니다: actual={actual_src!r}, expected={active_asset!r}')
    if actual_class != spec['figure_class']:
        errors.append(f'4쪽 figure class가 기준과 다릅니다: actual={actual_class!r}, expected={spec["figure_class"]!r}')

    actual = svg_stats(asset_path)
    for key in ('structure_sha256', 'element_count', 'image_count', 'viewBox'):
        if actual[key] != spec[key]:
            errors.append(f'4쪽 SVG 구조 불변식 위반 {key}: actual={actual[key]!r}, expected={spec[key]!r}')
    return errors

def self_test(root_dir: Path) -> list[str]:
    errors: list[str] = []
    config = json.loads((root_dir / 'portfolio-guard.json').read_text(encoding='utf-8'))
    base_root = ET.parse(root_dir / config['page4']['active_asset']).getroot()
    baseline = structure_digest(base_root)

    style_root = copy.deepcopy(base_root)
    next(iter(style_root.iter())).set('fill', '#123456')
    if structure_digest(style_root) != baseline:
        errors.append('자체검증 실패: fill 변경이 구조 변경으로 오인됐습니다.')

    geometry_root = copy.deepcopy(base_root)
    geometry_root.set('viewBox', '0 0 1353 1383')
    if structure_digest(geometry_root) == baseline:
        errors.append('자체검증 실패: viewBox 변경을 탐지하지 못했습니다.')

    coord_root = copy.deepcopy(base_root)
    coord_target = next((e for e in coord_root.iter() if 'x' in e.attrib), None)
    if coord_target is None:
        errors.append('자체검증 실패: x 좌표 요소를 찾지 못했습니다.')
    else:
        coord_target.set('x', str(float(coord_target.attrib['x']) + 1))
        if structure_digest(coord_root) == baseline:
            errors.append('자체검증 실패: x 좌표 변경을 탐지하지 못했습니다.')

    image_root = copy.deepcopy(base_root)
    parent_map = {child: parent for parent in image_root.iter() for child in parent}
    image_node = next((e for e in image_root.iter() if qname(e.tag) == 'image'), None)
    if image_node is None:
        errors.append('자체검증 실패: image 요소를 찾지 못했습니다.')
    else:
        parent_map[image_node].remove(image_node)
        if structure_digest(image_root) == baseline:
            errors.append('자체검증 실패: image 삭제를 탐지하지 못했습니다.')

    href_root = copy.deepcopy(base_root)
    image_node = next((e for e in href_root.iter() if qname(e.tag) == 'image'), None)
    if image_node is not None:
        href_key = next((k for k in image_node.attrib if qname(k) == 'href'), None)
        if href_key is not None:
            image_node.set(href_key, image_node.attrib[href_key] + '#changed')
            if structure_digest(href_root) == baseline:
                errors.append('자체검증 실패: image href 변경을 탐지하지 못했습니다.')
    return errors

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.')
    parser.add_argument('--self-test', action='store_true')
    args = parser.parse_args()
    root_dir = Path(args.root).resolve()
    errors = self_test(root_dir) if args.self_test else validate(root_dir)
    if errors:
        for error in errors:
            print(f'FAIL: {error}')
        return 1
    print('PASS: 포트폴리오 구조 검문 통과')
    return 0

if __name__ == '__main__':
    sys.exit(main())
