from pathlib import Path
import shutil

cache_dir = Path("cache-directory")

if cache_dir.exists() and cache_dir.is_dir():
    for item in cache_dir.iterdir():
        if item.is_dir():
            shutil.rmtree(item)
        else:
            item.unlink()
    print(f"Cleared contents of '{cache_dir}'.")
else:
    print(f"Directory not found: '{cache_dir}'")