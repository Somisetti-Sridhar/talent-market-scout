"""Package tracked source plus verified local deliverables, excluding secrets/cache."""
import subprocess
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

root = Path(__file__).resolve().parents[1]
tracked = subprocess.check_output(["git", "ls-files", "-z"], cwd=root).decode().split("\0")
extras = ["output/walkthrough.webm", "output/ui-desktop.png", "output/ui-mobile.png"]
target = root.parent / "talent-market-scout.zip"
with ZipFile(target, "w", ZIP_DEFLATED) as archive:
    for name in tracked + extras:
        if not name:
            continue
        path = root / name
        if path.name.startswith(".env") and path.name != ".env.example":
            raise RuntimeError("Refusing to package a private environment file")
        if path.is_file():
            archive.write(path, "talent-market-scout/" + name)
with ZipFile(target) as archive:
    assert archive.testzip() is None
    print(f"Verified {len(archive.namelist())} archive entries: {target}")
