"""Fallback Direct Bridge builder that drives the standalone esbuild CLI.

The canonical builder is tools/build_bridge_assets.cjs (esbuild JS API).
In restricted Windows sessions the JS API cannot spawn its protocol child
process (EPERM), while the standalone esbuild binary still runs. This driver
performs the same steps and produces the same runtime structure:

* one IIFE bundle per page, minified, no external entry scripts;
* inline CSS, inline bootstrap that decompresses '<name>.js.gz' from the
  host bridge (read_ui_bundle);
* Mermaid stays a global (globalThis.mermaid) exactly like the canonical
  plugin substitution.

Usage:
    python tools/build_bridge_assets_cli.py [--esbuild PATH]
"""
from __future__ import annotations

import argparse
import gzip
import json
import re
import shutil
import subprocess
import sys
from uuid import uuid4
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "public" / "bridge"
MERMAID_IMPORT = 'import("../../public/vendor/mermaid/assets/mermaid.core-nQedeAL4.js")'
MERMAID_REPLACEMENT = "Promise.resolve({default:globalThis.mermaid})"
BOOTSTRAP = """globalThis.__WEAVIEN_DIRECT_BRIDGE__=true;
(async()=>{
 if(typeof globalThis.pywebview?.api?.read_ui_bundle!=='function') await new Promise((resolve,reject)=>{
  const ready=()=>{if(typeof globalThis.pywebview?.api?.read_ui_bundle!=='function')return;clearTimeout(timer);window.removeEventListener('pywebviewready',ready);resolve();};
  const timer=setTimeout(()=>{window.removeEventListener('pywebviewready',ready);reject(Error('宿主桥接未就绪'));},15000);
  window.addEventListener('pywebviewready',ready);ready();
 });
 const result=await pywebview.api.read_ui_bundle(%NAME%);
 if(!result?.ok)throw Error(result?.error||'界面资源读取失败');
 if(typeof DecompressionStream!=='function')throw Error('请更新 Edge WebView2 Runtime；当前版本不支持本地资源解压');
 const bytes=Uint8Array.from(atob(result.data),c=>c.charCodeAt(0));
 const text=await new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).text();
 (0,eval)(text);
})().catch(error=>{console.error(error);const note=document.createElement('pre');note.textContent='桥接验证启动失败：'+error.message;document.body.append(note);});"""


def default_esbuild() -> Path:
    candidates = [
        ROOT / "_tools" / "node_modules" / "@esbuild" / "win32-x64" / "esbuild.exe",
        ROOT / "_tools" / "node_modules" / "esbuild" / "bin" / "esbuild",
    ]
    for candidate in candidates:
        if candidate.is_file():
            return candidate
    found = shutil.which("esbuild")
    return Path(found) if found else candidates[0]


def stage_sources(workdir: Path) -> Path:
    stage = workdir / "stage"
    shutil.copytree(ROOT / "js", stage / "js")
    shutil.copytree(ROOT / "public" / "codemirror", stage / "public" / "codemirror")
    (stage / "public" / "vendor").mkdir(parents=True, exist_ok=True)
    shutil.copy2(ROOT / "public" / "vendor" / "katex.mjs",
                 stage / "public" / "vendor" / "katex.mjs")
    engine = stage / "js" / "render" / "mermaid.js"
    source = engine.read_text(encoding="utf-8")
    if MERMAID_IMPORT not in source:
        raise RuntimeError("Mermaid adapter changed; inspect before rebuilding")
    engine.write_text(source.replace(MERMAID_IMPORT, MERMAID_REPLACEMENT), encoding="utf-8")
    return stage


def build_bundle(esbuild: Path, entry: Path, output: Path, workdir: Path) -> str:
    command = [
        str(esbuild), str(entry),
        "--bundle", "--format=iife", "--platform=browser", "--target=es2020",
        "--minify", "--legal-comments=inline", "--log-level=warning",
        '--define:import.meta.url="https://weavien.invalid/"',
        f"--outfile={output}",
    ]
    result = subprocess.run(command, cwd=str(workdir), capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise RuntimeError("esbuild failed: " + (result.stderr or result.stdout)[-2000:])
    return output.read_text(encoding="utf-8")


def build_page(esbuild: Path, stage: Path, workdir: Path,
               source_name: str, output_name: str, bundle_name: str) -> dict:
    html = (ROOT / source_name).read_text(encoding="utf-8")
    scripts = re.findall(r'<script type="module" src="([^"]+)"></script>', html)
    if len(scripts) != 1:
        raise RuntimeError(f"Expected one module entry: {source_name}")
    entry = stage / scripts[0].removeprefix("./")
    output = workdir / f"{bundle_name}.js"
    built = build_bundle(esbuild, entry, output, workdir)
    if re.search(r"\bimport\s*\(", built):
        raise RuntimeError("External dynamic imports remain in the bundle")

    code = "globalThis.__WEAVIEN_DIRECT_BRIDGE__=true;"
    if source_name == "index.html":
        code += (OUT / "vendor" / "mermaid-11.12.2.min.js").read_text(encoding="utf-8")
        code += ';mermaid.initialize({startOnLoad:false,securityLevel:"strict"});'
    code += ";" + built
    (OUT / f"{bundle_name}.js.gz").write_bytes(gzip.compress(code.encode("utf-8"), 9, mtime=0))

    html = re.sub(
        r'<link rel="stylesheet" href="([^"]+)">',
        lambda match: "<style>" + (ROOT / match.group(1).removeprefix("./")).read_text(encoding="utf-8") + "</style>",
        html,
    )
    html = re.sub(r'<link rel="icon"[^>]+>', "", html)
    bootstrap = BOOTSTRAP.replace("%NAME%", json.dumps(bundle_name))
    bootstrap = "<script>" + bootstrap.replace("</script", "<\\/script") + "</script>"
    html = html.replace(
        f'<script type="module" src="{scripts[0]}"></script>', bootstrap)
    size = len(html.encode("utf-8"))
    if size > 1_000_000:
        raise RuntimeError("Bootstrap exceeds conservative WebView2 HTML limit")
    (OUT / output_name).write_text(html, encoding="utf-8", newline="")
    return {"page": output_name, "bytes": size, "bundleBytes": len(code)}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--esbuild", type=Path, default=default_esbuild())
    args = parser.parse_args()
    if not args.esbuild.is_file():
        print(f"esbuild binary not found: {args.esbuild}", file=sys.stderr)
        return 2
    OUT.mkdir(parents=True, exist_ok=True)
    # mkdtemp() creates mode 0o700, which becomes an owner-only DACL on
    # Windows and blocks the staged tree; create an inheriting directory.
    workdir = ROOT / "_tmp_runs" / f"weavien-bridge-{uuid4().hex[:8]}"
    workdir.mkdir(parents=True)
    try:
        stage = stage_sources(workdir)
        results = [
            build_page(args.esbuild, stage, workdir, "index.html", "main.html", "main"),
            build_page(args.esbuild, stage, workdir, "template-editor.html", "templates.html", "templates"),
        ]
        print(json.dumps({"ok": True, "pages": results}, ensure_ascii=False, indent=2))
        return 0
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


if __name__ == "__main__":
    raise SystemExit(main())