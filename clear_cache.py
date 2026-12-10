from pathlib import Path
import shutil

def clear_cache():
    cache_dir = Path("cache-directory")
    if cache_dir.exists() and cache_dir.is_dir():
        for item in cache_dir.iterdir():
            shutil.rmtree(item) if item.is_dir() else item.unlink()

if __name__ == "__main__":
    clear_cache()