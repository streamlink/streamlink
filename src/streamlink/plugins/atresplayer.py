"""
$description Spanish live TV channels from Atresmedia Television, including Antena 3 and laSexta.
$url atresplayer.com
$type live
$region Spain
"""

from __future__ import annotations

import re
import threading
import time
from typing import TYPE_CHECKING
from urllib.parse import urlparse

from streamlink.logger import getLogger
from streamlink.plugin import Plugin, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.session.http import SSLContextAdapter
from streamlink.stream.dash import DASHStream
from streamlink.stream.hls import HLSStream
from streamlink.utils.url import update_scheme


if TYPE_CHECKING:
    from collections.abc import Callable


log = getLogger(__name__)


_TOKEN_RE = re.compile(r"^(https?://[^/]+/)([^/]+)(/.*)$")
_REFRESH_COOLDOWN_SECS = 10.0


def _extract_token(url: str) -> tuple[str, str] | None:
    match = _TOKEN_RE.match(url)
    if not match:
        return None
    return urlparse(url).netloc, match.group(2)


def _replace_token(url: str, new_token: str) -> str:
    match = _TOKEN_RE.match(url)
    if not match:
        return url
    return f"{match.group(1)}{new_token}{match.group(3)}"


class AtresPlayerCDNAdapter(SSLContextAdapter):
    """Refreshes signed Atresmedia CDN tokens when Fastly returns HTTP 492."""

    def __init__(
        self,
        fetch_sources: Callable[[], dict],
        cdn_host: str,
        initial_token: str,
        *args,
        **kwargs,
    ):
        super().__init__(*args, **kwargs)
        self._fetch_sources = fetch_sources
        self._cdn_host = cdn_host
        self._token = initial_token
        self._lock = threading.Lock()
        self._last_refresh = 0.0

    def _refresh_token(self, failed_token: str) -> str | None:
        with self._lock:
            if self._token != failed_token:
                return self._token
            now = time.monotonic()
            if now - self._last_refresh < _REFRESH_COOLDOWN_SECS:
                return None
            self._last_refresh = now
            sources = self._fetch_sources()
            for _, src in sources.get("sourcesLive", []):
                extracted = _extract_token(src)
                if extracted and extracted[0] == self._cdn_host:
                    self._token = extracted[1]
                    log.debug(f"Refreshed CDN token for {self._cdn_host}")
                    return self._token
            return None

    def send(self, request, *args, **kwargs):
        if request.url:
            request.url = _replace_token(request.url, self._token)
        response = super().send(request, *args, **kwargs)
        if response.status_code == 492 and request.url:
            log.warning(
                "HTTP 492 on %s (x-token-msg=%r, x-served-by=%r); refreshing token",
                self._cdn_host,
                response.headers.get("x-token-msg"),
                response.headers.get("x-served-by"),
            )
            extracted = _extract_token(request.url)
            failed_token = extracted[1] if extracted else ""
            new_token = self._refresh_token(failed_token)
            if new_token and new_token != failed_token:
                response.close()
                retry_req = request.copy()
                retry_req.url = _replace_token(request.url, new_token)
                return super().send(retry_req, *args, **kwargs)
        return response


@pluginmatcher(
    re.compile(r"https?://(?:www\.)?atresplayer\.com/directos/.+"),
)
class AtresPlayer(Plugin):
    _live_api_url = "https://api.atresplayer.com/client/v1/row/live"
    _stream_priorities = {
        "application/hls+legacy": 0,
        "application/hls+legacyv3": 1,
        "application/hls+ssai": 2,
        "application/vnd.apple.mpegurl": 3,
        "application/dash+ssai": 4,
        "application/dash+xml": 5,
        "application/hls+hevc": 6,
        "application/dash+hevc": 7,
    }

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.url = update_scheme("https://", f"{self.url.rstrip('/')}/")

    def _fetch_sources(self, video_api_url: str) -> dict:
        return self.session.http.get(
            video_api_url,
            acceptable_status=(200, 403),
            schema=validate.Schema(
                validate.parse_json(),
                validate.any(
                    {
                        "error": str,
                        "error_description": str,
                    },
                    {
                        "sourcesLive": [
                            validate.all(
                                {
                                    "src": validate.url(),
                                    validate.optional("type"): str,
                                },
                                validate.union_get("type", "src"),
                            ),
                        ],
                    },
                ),
            ),
        )

    def _mount_cdn_adapter(self, video_api_url: str, streamsrc: str) -> None:
        extracted = _extract_token(streamsrc)
        if not extracted:
            return
        cdn_host, token = extracted
        adapter = AtresPlayerCDNAdapter(
            fetch_sources=lambda: self._fetch_sources(video_api_url),
            cdn_host=cdn_host,
            initial_token=token,
        )
        self.session.http.mount(f"https://{cdn_host}/", adapter)

    def _get_streams(self):
        channel_path = urlparse(self.url).path

        log.debug(f"Channel path: {channel_path}")

        channels = self.session.http.get(
            self._live_api_url,
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "itemRows": [
                        {
                            "link": {
                                "url": str,
                                "href": validate.url(),
                            },
                        },
                    ],
                },
                validate.get("itemRows"),
            ),
        )

        channel = next(
            (item for item in channels if item["link"]["url"] == channel_path),
            None,
        )

        if not channel:
            log.error(f"Could not find live channel: {channel_path}")
            return

        page_api_url = channel["link"]["href"]

        log.debug(f"Page API URL: {page_api_url}")

        video_api_url = self.session.http.get(
            page_api_url,
            schema=validate.Schema(
                validate.parse_json(),
                {
                    "urlVideo": validate.url(),
                },
                validate.get("urlVideo"),
            ),
        )

        log.debug(f"Video API URL: {video_api_url}")

        sources = self._fetch_sources(video_api_url)

        if "error" in sources:
            log.error(f"Player API error: {sources['error']} - {sources['error_description']}")
            return

        for streamtype, streamsrc in sorted(
            sources.get("sourcesLive", []),
            key=lambda source: self._stream_priorities.get(source[0], -1),
            reverse=True,
        ):
            log.debug(f"Stream source: {streamsrc} ({streamtype or 'n/a'})")

            if streamtype in (
                "application/vnd.apple.mpegurl",
                "application/hls+legacy",
                "application/hls+legacyv3",
                "application/hls+ssai",
                "application/hls+hevc",
            ):
                self._mount_cdn_adapter(video_api_url, streamsrc)
                streams = HLSStream.parse_variant_playlist(
                    self.session,
                    streamsrc,
                )

                if not streams:
                    yield "live", HLSStream(self.session, streamsrc)
                else:
                    yield from streams.items()

                return

            elif streamtype in (
                "application/dash+xml",
                "application/dash+ssai",
                "application/dash+hevc",
            ):
                self._mount_cdn_adapter(video_api_url, streamsrc)
                streams = DASHStream.parse_manifest(
                    self.session,
                    streamsrc,
                )

                if streams:
                    yield from streams.items()
                    return


__plugin__ = AtresPlayer
