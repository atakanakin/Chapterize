import json
import urllib.error
import urllib.request
from typing import IO, Mapping, Optional, Union


class HttpError(Exception):
    """
    A request without a usable answer. status is None if the server was not reached.

    The message leaves out the URL and the headers, because they can hold keys.
    """

    def __init__(self, status: Optional[int], detail: str, retry_after: float = 0):
        super().__init__(f"HTTP {status}: {detail}" if status else detail)
        self.status = status
        self.retry_after = retry_after

    @property
    def is_temporary(self) -> bool:
        return self.status is None or self.status == 429 or self.status >= 500


def post(
    url: str,
    data: Union[bytes, IO[bytes]],
    headers: Mapping[str, str],
    timeout: float = 60,
) -> dict:
    """Sends a POST request and returns the JSON answer."""
    request = urllib.request.Request(url, data, dict(headers), method="POST")
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            return json.load(response)
    except urllib.error.HTTPError as error:
        detail = error.read(500).decode(errors="replace").strip() or error.reason
        wait = error.headers.get("Retry-After", "")
        raise HttpError(error.code, detail, int(wait) if wait.isdigit() else 0) from None
    except (OSError, ValueError) as error:
        reason = getattr(error, "reason", error)
        raise HttpError(None, f"No usable answer: {reason}") from None
