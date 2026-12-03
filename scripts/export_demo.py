"""Export the public showcase without runtime files, credentials, or local links."""
from __future__ import annotations

import argparse
from pathlib import Path
import shutil

REPOSITORY = 'https://github.com/huiyuecs/Forge-Self-Evolving-Agent-Runtime'


def export_demo(output: Path) -> None:
    source = Path(__file__).resolve().parents[1] / 'src/forge_runtime/web'
    output.mkdir(parents=True, exist_ok=True)
    # Use a new directory so unrelated files cannot enter the deployment package.
    if any(output.iterdir()):
        raise ValueError('Choose an empty output directory for the public showcase')
    for name in ('demo.mjs', 'demo-data.mjs', 'demo.css', 'styles.css'):
        shutil.copyfile(source / name, output / name)
    html = (source / 'demo.html').read_text(encoding='utf-8')
    html = html.replace('href="/demo.html"', 'href="/"')
    html = html.replace(
        '<a class="button secondary demo-live" href="/">Open Live Workspace</a>',
        f'<a class="button secondary demo-live" href="{REPOSITORY}" target="_blank" rel="noopener noreferrer">Explore the source on GitHub</a>',
    ).replace(
        '<a href="/">View real runtime data</a>',
        f'<a href="{REPOSITORY}" target="_blank" rel="noopener noreferrer">View source code</a>',
    )
    html = html.replace(
        '<meta name="color-scheme" content="dark">',
        '<meta name="color-scheme" content="dark"><meta name="description" content="Explore Forge, an agent runtime for long-horizon tasks, through interactive examples of tool execution, context folding, skills, and memory.">',
    )
    (output / 'index.html').write_text(html, encoding='utf-8')
    script = (output / 'demo.mjs').read_text(encoding='utf-8').replace(
        '<a class="button secondary" href="/">Inspect real evaluation status</a>',
        '<p>Formal benchmark execution and grading are pending. No accuracy is claimed in this showcase.</p>',
    )
    (output / 'demo.mjs').write_text(script, encoding='utf-8')
    for path in output.iterdir():
        text = path.read_text(encoding='utf-8')
        if any(marker in text for marker in ('127.0.0.1', 'localhost', '/api/', 'Open Live Workspace')):
            raise ValueError(f'Unexpected runtime reference in {path.name}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, default=Path('dist/demo'))
    args = parser.parse_args()
    export_demo(args.output)
    print(f'Exported static showcase to {args.output}')
