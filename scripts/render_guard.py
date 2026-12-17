#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from playwright.sync_api import sync_playwright

def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--root', default='.')
    parser.add_argument('--artifact-dir', default='artifacts')
    args = parser.parse_args()
    root = Path(args.root).resolve()
    artifact_dir = root / args.artifact_dir
    artifact_dir.mkdir(parents=True, exist_ok=True)
    config = json.loads((root / 'portfolio-guard.json').read_text(encoding='utf-8'))
    expected_src = config['page4']['active_asset']
    failures: list[str] = []

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(viewport={'width': 1440, 'height': 1800}, device_scale_factor=1)
        page.emulate_media(media='print')
        page.goto((root / 'index.html').as_uri(), wait_until='networkidle')
        data = page.evaluate(
            """(expectedSrc) => {
                const sections = [...document.querySelectorAll('section[data-page]')];
                const p4 = document.querySelector('section[data-page="4"]');
                const img = p4?.querySelector('figure img');
                const pageBox = p4?.getBoundingClientRect();
                const imgBox = img?.getBoundingClientRect();
                const broken = [...document.images].filter(i => !i.complete || i.naturalWidth === 0).map(i => i.getAttribute('src'));
                return {
                    pageCount: sections.length,
                    pageOverflow: sections.map(s => ({page: s.dataset.page, overflowX: s.scrollWidth - s.clientWidth, overflowY: s.scrollHeight - s.clientHeight})),
                    imgSrc: img?.getAttribute('src') ?? null,
                    imageLoaded: !!img && img.complete && img.naturalWidth > 0 && img.naturalHeight > 0,
                    imageInsidePage: !!(pageBox && imgBox) && imgBox.left >= pageBox.left - 1 && imgBox.top >= pageBox.top - 1 && imgBox.right <= pageBox.right + 1 && imgBox.bottom <= pageBox.bottom + 1,
                    brokenImages: broken,
                    expectedSrc,
                };
            }""",
            expected_src,
        )
        if data['pageCount'] != 9:
            failures.append(f"페이지 수가 9가 아닙니다: {data['pageCount']}")
        if data['imgSrc'] != expected_src:
            failures.append(f"4쪽 이미지 참조가 다릅니다: {data['imgSrc']} != {expected_src}")
        if not data['imageLoaded']:
            failures.append('4쪽 SVG가 정상 로드되지 않았습니다.')
        if not data['imageInsidePage']:
            failures.append('4쪽 SVG가 페이지 경계를 벗어났습니다.')
        if data['brokenImages']:
            failures.append(f"깨진 이미지가 있습니다: {data['brokenImages']}")
        for item in data['pageOverflow']:
            if item['overflowX'] > 1 or item['overflowY'] > 1:
                failures.append(f"{item['page']}쪽 overflow: x={item['overflowX']}, y={item['overflowY']}")
        page.locator('section[data-page="4"]').screenshot(path=str(artifact_dir / 'page-4.png'))
        browser.close()

    if failures:
        for failure in failures:
            print(f'FAIL: {failure}')
        return 1
    print('PASS: Chromium 렌더 검문 통과')
    return 0

if __name__ == '__main__':
    sys.exit(main())
