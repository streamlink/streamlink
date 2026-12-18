"""
$description Russian live-streaming platform for gaming and esports, owned by VKontakte. Formerly called vkplay.
$url live.vkvideo.ru
$url live.vkplay.ru
$url vkplay.live
$type live, vod
$metadata id
$metadata author
$metadata category
$metadata title
"""

import re
from contextlib import suppress

from streamlink.logger import getLogger
from streamlink.plugin import Plugin, PluginError, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.dash import DASHStream
from streamlink.stream.hls import HLSStream
from streamlink.stream.http import HTTPStream


log = getLogger(__name__)


@pluginmatcher(
    re.compile(r"https?://(?:live\.vk(?:video|play)\.ru|vkplay\.live)/(?P<channel_name>\w+)(?:/?$|(?P<vod>/record/[^?#]+))"),
)
class VKvideolive(Plugin):
    API_URL = "https://api.live.vkvideo.ru/v1"

    _WEIGHTS = {
        "quad_hd": 5,
        "full_hd": 4,
        "high": 3,
        "medium": 2,
        "low": 1,
    }

    @classmethod
    def stream_weight(cls, stream: str) -> tuple[float, str]:
        if stream in cls._WEIGHTS:
            return cls._WEIGHTS[stream], "vkvideolive"

        return super().stream_weight(stream)

    def _query_api(self, channel_name, vod):
        schema_data = validate.all(
            {
                validate.optional("category"): validate.all(
                    {
                        "title": str,
                    },
                    validate.get("title"),
                ),
                "title": str,
                "data": validate.any(
                    [
                        validate.all(
                            {
                                "vid": str,
                                "playerUrls": [
                                    validate.all(
                                        {
                                            "type": str,
                                            "url": validate.any("", validate.url()),
                                        },
                                        validate.union_get("type", "url"),
                                    ),
                                ],
                            },
                            validate.union_get("vid", "playerUrls"),
                        ),
                    ],
                    [],
                ),
            },
            validate.union_get(
                "category",
                "title",
                ("data", 0),
            ),
        )
        schema_response = validate.any(
            validate.all(
                {"error": str, "error_description": str},
                validate.get("error_description"),
            ),
            schema_data,
        )

        if not vod:
            schema = schema_response
        else:
            schema = validate.all(
                {
                    "data": {
                        "record": schema_response,
                    },
                },
                validate.get(("data", "record")),
            )

        data = self.session.http.get(
            f"{self.API_URL}/blog/{channel_name}/public_video_stream{vod}",
            headers={"Referer": self.url},
            acceptable_status=(200, 404),
            schema=validate.Schema(
                validate.parse_json(),
                schema,
            ),
        )
        if isinstance(data, str):
            raise PluginError(f"VKvideo API error: {data}")

        return data

    def _get_streams(self):
        self.author = self.match["channel_name"]
        log.debug(f"Channel name: {self.author}")
        vod = self.match["vod"] or ""
        log.debug(f"VOD: {vod}")

        data = self._query_api(channel_name=self.author, vod=vod)

        self.category, self.title, streamdata = data
        if not streamdata:
            return

        self.id, streams = streamdata

        if vod:
            return {
                streamtype: HTTPStream(self.session, streamurl)
                for streamtype, streamurl in streams
                if streamurl and streamtype in self._WEIGHTS
            }

        for streamtype, streamurl in streams:
            if not streamurl or streamtype not in ("live_hls", "live_playback_hls", "live_ondemand_hls"):
                continue
            with suppress(Exception):
                return HLSStream.parse_variant_playlist(self.session, streamurl)

        for streamtype, streamurl in streams:
            if not streamurl or streamtype not in ("live_dash", "live_playback_dash", "live_ondemand_dash"):
                continue
            with suppress(Exception):
                return DASHStream.parse_manifest(self.session, streamurl)


__plugin__ = VKvideolive
