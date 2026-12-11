"""Build and install both distribution paths, then check the offline docs byte-for-byte."""

import hashlib
import json
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from markdown_it import MarkdownIt

ROOT = Path(__file__).resolve().parents[1]
DOCS = ROOT / "src" / "agentonboard" / "docs"


def check_links(pages: dict[str, str]) -> None:
    parser = MarkdownIt()
    parsed = {name: parser.parse(text) for name, text in pages.items()}
    anchors: dict[str, set[str]] = {}
    for name, tokens in parsed.items():
        used: set[str] = set()
        for i, token in enumerate(tokens):
            if token.type == "heading_open":
                text = "".join(
                    child.content
                    for child in tokens[i + 1].children or []
                    if child.type in ("text", "code_inline", "image")
                )
                # Bundled headings use letters/numbers, spaces, underscores and dashes.
                base = re.sub(r"[^\w\s-]", "", text.lower()).replace(" ", "-")
                slug, suffix = base, 0
                while slug in used:
                    suffix += 1
                    slug = f"{base}-{suffix}"
                used.add(slug)
        anchors[name] = used
    for name, tokens in parsed.items():
        for token in tokens:
            for child in token.children or []:
                if child.type != "link_open":
                    continue
                href = str(child.attrGet("href"))
                if urlsplit(href).scheme:
                    continue
                url = urlsplit(urljoin(f"https://snapshot.local/{name}", href))
                target = unquote(url.path.lstrip("/"))
                assert target in pages, f"Missing local page: {name} -> {href}"
                assert not url.fragment or unquote(url.fragment) in anchors[target], (
                    f"Missing local anchor: {name} -> {href}"
                )


def check_docs(directory: Path, expected: dict) -> None:
    manifest = json.loads((directory / "manifest.json").read_text())
    assert manifest == expected, "Packaged manifest differs"
    assert sorted(str(p.relative_to(directory)) for p in directory.rglob("*.md")) == sorted(
        manifest["files"]
    ), "Packaged documentation inventory differs"
    for name, expected_hash in manifest["files"].items():
        assert hashlib.sha256((directory / name).read_bytes()).hexdigest() == expected_hash, name
    for name in ("index.md", "quickstart.md", "security.md", "fastapi.md", "nextjs.md"):
        assert name in manifest["files"], f"Missing {name}"
    check_links({name: (directory / name).read_text() for name in manifest["files"]})


def main() -> None:
    manifest = json.loads((DOCS / "manifest.json").read_text())
    check_docs(DOCS, manifest)
    with tempfile.TemporaryDirectory(prefix="agentonboard-docs-") as temporary:
        temp = Path(temporary)
        # uv's default build builds the sdist first, then builds the wheel from that sdist.
        for label, flags in (("direct", ["--wheel"]), ("from-sdist", [])):
            output = temp / label
            subprocess.run(
                ["uv", "build", *flags, "--out-dir", str(output)],
                cwd=ROOT,
                check=True,
            )
            wheel = next(output.glob("*.whl"))
            env = temp / f"env-{label}"
            subprocess.run([sys.executable, "-m", "venv", "--without-pip", str(env)], check=True)
            python = env / ("Scripts/python.exe" if sys.platform == "win32" else "bin/python")
            subprocess.run(
                [
                    "uv",
                    "pip",
                    "install",
                    "--offline",
                    "--no-deps",
                    "--python",
                    str(python),
                    str(wheel),
                ],
                check=True,
            )
            # Do not import the SDK: this isolated install deliberately has no runtime dependencies.
            installed = subprocess.check_output(
                [
                    str(python),
                    "-c",
                    "from importlib.metadata import distribution; "
                    "print(distribution('agentonboard-sdk').locate_file('agentonboard/docs'))",
                ],
                text=True,
                cwd=temp,
            ).strip()
            check_docs(Path(installed), manifest)
            print(f"Verified {len(manifest['files'])} installed docs ({label}).")


if __name__ == "__main__":
    main()
