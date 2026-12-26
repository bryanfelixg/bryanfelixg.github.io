import json
from pathlib import Path
from tempfile import NamedTemporaryFile


ASSETS = Path(__file__).resolve().parents[1] / "assets"


def write_snapshot(path, articles):
    contents = json.dumps(articles, indent=4, ensure_ascii=False) + "\n"
    output = NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False)
    temporary = Path(output.name)
    try:
        with output:
            output.write(contents)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)
