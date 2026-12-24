"""Opt-in public web research through Tapline."""
import json
from urllib.error import HTTPError, URLError
from urllib.parse import urlencode
from urllib.request import HTTPRedirectHandler, Request, build_opener

SEARCH_PATHS = {
    "brave": "/v1/brave-search/search",
    "bing": "/v1/bing/search",
}


class TaplineError(Exception):
    """A search could not be completed."""


class _NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def search(engine: str, query: str, api_key: str) -> dict:
    query = query.strip()
    if not 1 <= len(query) <= 400:
        raise TaplineError("Enter a search query between 1 and 400 characters.")
    if not api_key.strip():
        raise TaplineError("Set TAPLINE_API_KEY before running a search.")

    url = f"https://api.tapline.sh{SEARCH_PATHS[engine]}?{urlencode({'query': query})}"
    request = Request(url, headers={"X-API-Key": api_key.strip(), "Accept": "application/json"})
    try:
        with build_opener(_NoRedirect()).open(request, timeout=20) as response:
            result = json.load(response)
    except HTTPError as exc:
        raise TaplineError(f"Tapline returned HTTP {exc.code}.") from None
    except (URLError, TimeoutError):
        raise TaplineError("Could not reach Tapline.") from None
    except (ValueError, UnicodeError):
        raise TaplineError("Tapline returned invalid JSON.") from None
    if not isinstance(result, dict):
        raise TaplineError("Tapline returned an unexpected response.")
    return result
