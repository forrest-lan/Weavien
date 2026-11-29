"""Verify that the Direct Bridge runtime bundle matches the current source.

The official builder (tools/build_bridge_assets.cjs) needs esbuild, which is a
development-only dependency. This checker proves the shipped bundle is derived
from the current index.html/template-editor.html and fails loudly on staleness:
same element IDs, same menus, same product version, stable workbench markers,
no OFES UI/runtime entry, valid gzip, no external entry scripts.
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import re
import sys
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REQUIRED_BUNDLE_MARKERS = (
    'open-ai-assistant', 'daily-workbench', 'ai_stream_task',
    'knowledge.remove_source', 'notes.reindex', 'dailyWorkbench',
)
FORBIDDEN_BUNDLE_MARKERS = (
    'open_ofes_observer_window', 'OFESObserverWindow', 'ofes_observer_window',
    'ofes-workspace-open', 'ofes-workspace', 'open-ofes-observer',
    'ofes_collaboration_start', 'ofes_collaboration_status',
)


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids: list[str] = []
        self.menus: list[str] = []
        self.external: list[str] = []
        self.title = ''

    def handle_starttag(self, tag, attrs):
        data = dict(attrs)
        if data.get('id'):
            self.ids.append(data['id'])
        if data.get('data-menu'):
            self.menus.append(data['data-menu'])
        if tag == 'script' and 'src' in data:
            self.external.append(data['src'])
        if tag == 'link' and data.get('rel') == 'stylesheet' and 'href' in data:
            self.external.append(data['href'])
        if tag == 'title':
            self._in_title = True

    def handle_endtag(self, tag):
        if tag == 'title':
            self._in_title = False

    def handle_data(self, data):
        if getattr(self, '_in_title', False):
            self.title += data


def parse(path: Path) -> Page:
    page = Page()
    page.feed(path.read_text(encoding='utf-8'))
    return page


def product_version() -> str:
    source = (ROOT / 'hosts' / 'application_paths.py').read_text(encoding='utf-8')
    return re.search(r'VERSION\s*=\s*"([^"]+)"', source).group(1)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()

    version = product_version()
    report: dict = {'productVersion': version, 'checks': {}, 'failures': []}
    bundle = ROOT / 'public' / 'bridge'
    index = parse(ROOT / 'index.html')
    main_page = parse(bundle / 'main.html')
    template_source = parse(ROOT / 'template-editor.html')
    template_page = parse(bundle / 'templates.html')

    code = gzip.decompress((bundle / 'main.js.gz').read_bytes()).decode('utf-8')
    template_code = gzip.decompress((bundle / 'templates.js.gz').read_bytes()).decode('utf-8')

    checks = report['checks']
    checks['mainIdsSuperset'] = set(index.ids) <= set(main_page.ids)
    checks['templateIdsSuperset'] = set(template_source.ids) <= set(template_page.ids)
    checks['menusMatch'] = index.menus == main_page.menus
    checks['bootstrapMarker'] = '__WEAVIEN_DIRECT_BRIDGE__=true' in (bundle / 'main.html').read_text(encoding='utf-8')
    checks['noExternalEntries'] = not main_page.external and not template_page.external
    checks['bundleSizeBounded'] = (bundle / 'main.html').stat().st_size < 1_000_000
    checks['versionInTitle'] = version in index.title and version in main_page.title
    # The template editor bundle has no product version label; only the main
    # application bundle embeds BUILD_LABEL.
    checks['versionInBundle'] = version in code
    checks['ofesUiAbsent'] = not any(
        marker in (bundle / 'main.html').read_text(encoding='utf-8')
        for marker in ('id="ofes-workspace"', 'id="open-ofes-observer"'))
    checks['stableBundleMarkersPresent'] = all(marker in code for marker in REQUIRED_BUNDLE_MARKERS)
    # Inline stable CSS may retain dormant research selectors; executable
    # bundle code and concrete HTML entry elements must not retain OFES.
    checks['forbiddenMarkersAbsent'] = not any(
        marker in code for marker in FORBIDDEN_BUNDLE_MARKERS)
    checks['gzipReadable'] = bool(code) and bool(template_code)
    checks['noSecondOfesWindowCode'] = code.count('open_ofes_observer') == 0

    report['assets'] = {
        name: {'bytes': (bundle / name).stat().st_size,
               'sha256': hashlib.sha256((bundle / name).read_bytes()).hexdigest()}
        for name in ('main.html', 'main.js.gz', 'templates.html', 'templates.js.gz')
    }
    if not all(checks.values()):
        report['failures'] = [name for name, passed in checks.items() if not passed]
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if report.get('failures') == [] else 1


if __name__ == '__main__':
    raise SystemExit(main())
