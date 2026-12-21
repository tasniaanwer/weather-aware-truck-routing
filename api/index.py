"""Vercel entry point: the Django API as one Python function. The React build is served statically.

vercel.json sends every /api/<path> here as /api/index?__path=<path>, so the path Django
should see is put back before the request reaches it.
"""
import sys
from pathlib import Path
from urllib.parse import parse_qsl, urlencode

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "backend"))

from config.wsgi import application  # noqa: E402  (needs the path above)


def app(environ, start_response):
    query = parse_qsl(environ.get("QUERY_STRING", ""), keep_blank_values=True)
    wanted = [value for key, value in query if key == "__path"]
    if wanted:
        environ["PATH_INFO"] = "/api/" + wanted[0].lstrip("/")
        environ["QUERY_STRING"] = urlencode([(k, v) for k, v in query if k != "__path"])
    return application(environ, start_response)
