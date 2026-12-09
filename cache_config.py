# cache_config.py
from flask_caching import Cache

cache = Cache()

def init_cache(server):
    cache.init_app(
        server,
        config={
            # FileSystemCache works across multiple Gunicorn/Waitress workers
            # without needing a separate Redis server.
            "CACHE_TYPE": "FileSystemCache",
            "CACHE_DIR": "cache-directory",
            "CACHE_THRESHOLD": 500,        # Max cached items before old ones are evicted
            "CACHE_DEFAULT_TIMEOUT": 3600, # 1 hour (in seconds)
        },
    )