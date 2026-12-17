#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import mimetypes
import re
import shutil
import subprocess
import tempfile
from base64 import b64encode
from pathlib import Path

from bs4 import BeautifulSoup
from PIL import Image, ImageChops, ImageDraw
from playwright.sync_api import sync_playwright


def embedded(root: Path) -> str:
    soup = BeautifulSoup((root / "index.html").read_text(encoding="utf-8"), "html.parser")
    css = (root / "style.css").read_text(encoding="utf-8")

    for link in soup.select('link[rel="stylesheet"]'):
        style = soup.new_tag("style")
        style.string = css
        link.replace_with(style)

    for img in soup.select("img[src]"):
        file = root / img["src"]
        if not file.exists():
            continue
        mime = mimetypes.guess_type(file.name)[0]
        if mime is None:
            mime = "image/svg+xml" if file.suffix.lower() == ".svg" else "application/octet-stream"
        img["src"] = "data:" + mime + ";base64," + b64encode(file.read_bytes()).decode()

    return str(soup)


def git(root: Path, *args: str) -> str:
    cp = subprocess.run(
        ["git", "-C", str(root), *args],
        check=True,
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
    )
    return cp.stdout


def visual_diff_required(root: Path, base_sha: str) -> tuple[bool, list[str]]:
    meta = json.loads((root / "guard/portfolio-claims.json").read_text(encoding="utf-8"))
    head = git(root, "rev-parse", "HEAD").strip()
    log = git(root, "log", "--format=%H%x1f%B%x1e", f"{base_sha}..{head}")

    required = False
    contracts: list[str] = []
    for block in [item for item in log.split("\x1e") if item.strip()]:
        sha, body = block.strip().split("\x1f", 1)
        parents = git(root, "rev-list", "--parents", "-n", "1", sha).strip().split()
        if len(parents) > 2:
            continue

        ids = re.findall(r"^Portfolio-Contract:\s*(\S+)\s*$", body, re.M)
        for contract_id in ids:
            contract = meta.get("contracts", {}).get(contract_id, {})
            contracts.append(contract_id)
            required = required or bool(contract.get("requiresVisualDiff", False))

    return required, contracts


def browser_launch_kwargs() -> dict:
    kwargs: dict = {
        "headless": True,
        "args": ["--no-sandbox", "--disable-dev-shm-usage"],
    }
    for candidate in ("google-chrome", "google-chrome-stable", "chromium", "chromium-browser"):
        executable = shutil.which(candidate)
        if executable:
            kwargs["executable_path"] = executable
            break
    return kwargs


def render(root: Path, output: Path) -> dict:
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(**browser_launch_kwargs())
        page = browser.new_page(viewport={"width": 1100, "height": 1400}, device_scale_factor=1)
        page.emulate_media(media="print")
        page.set_content(embedded(root), wait_until="load")
        page.evaluate("document.fonts.ready")

        info = page.evaluate(
            """() => ({
                count: document.querySelectorAll('section[data-page]').length,
                broken: [...document.images]
                    .filter(i => !i.complete || !i.naturalWidth)
                    .map(i => i.getAttribute('alt') || 'image'),
                overflow: [...document.querySelectorAll('section[data-page]')]
                    .map(s => ({
                        p: s.dataset.page,
                        x: s.scrollWidth - s.clientWidth,
                        y: s.scrollHeight - s.clientHeight
                    }))
            })"""
        )
        page.locator('section[data-page="4"]').screenshot(path=str(output))
        browser.close()
        return info


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--root", default=".")
    parser.add_argument("--base-sha", required=True)
    parser.add_argument("--artifact-dir", default="artifacts/compare")
    args = parser.parse_args()

    root = Path(args.root).resolve()
    artifact_dir = root / args.artifact_dir
    artifact_dir.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as temp_dir:
        base = Path(temp_dir) / "base"
        subprocess.run(
            ["git", "-C", str(root), "worktree", "add", "--detach", str(base), args.base_sha],
            check=True,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            before_info = render(base, artifact_dir / "before-page4.png")
            after_info = render(root, artifact_dir / "after-page4.png")
        finally:
            subprocess.run(
                ["git", "-C", str(root), "worktree", "remove", "--force", str(base)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
            )

    before = Image.open(artifact_dir / "before-page4.png").convert("RGB")
    after = Image.open(artifact_dir / "after-page4.png").convert("RGB")
    diff = ImageChops.difference(before, after)
    bbox = diff.getbbox()
    changed = sum(1 for pixel in diff.getdata() if max(pixel) > 8)
    total = before.width * before.height

    visual_diff = Image.new("RGB", before.size, "white")
    visual_diff.putdata(
        [(min(255, r * 6), min(255, g * 6), min(255, b * 6)) for r, g, b in diff.getdata()]
    )
    visual_diff.save(artifact_dir / "diff-page4.png")

    sheet = Image.new("RGB", (before.width * 2, before.height + 44), "white")
    sheet.paste(before, (0, 44))
    sheet.paste(after, (before.width, 44))
    draw = ImageDraw.Draw(sheet)
    draw.text((12, 12), "BEFORE", fill="black")
    draw.text((before.width + 12, 12), "AFTER", fill="black")
    sheet.save(artifact_dir / "before-after-page4.png")

    require_diff, contracts = visual_diff_required(root, args.base_sha)
    report = {
        "before": before_info,
        "after": after_info,
        "size": before.size,
        "diffBBox": bbox,
        "changedPixels": changed,
        "totalPixels": total,
        "diffRatio": changed / total,
        "requiresVisualDiff": require_diff,
        "contracts": contracts,
    }
    (artifact_dir / "render-compare.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )

    failures: list[str] = []
    for name, info in (("before", before_info), ("after", after_info)):
        if info["count"] != 9:
            failures.append(f"{name} pageCount={info['count']}")
        if info["broken"]:
            failures.append(f"{name} broken={info['broken']!r}")
        bad_overflow = [value for value in info["overflow"] if value["x"] > 1 or value["y"] > 1]
        if bad_overflow:
            failures.append(f"{name} overflow={bad_overflow!r}")

    if require_diff and changed == 0:
        failures.append("visual diff is zero but contract requires visual change")

    for failure in failures:
        print("FAIL", failure)
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
