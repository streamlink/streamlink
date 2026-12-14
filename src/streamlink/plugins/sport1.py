"""
$description sport1 live TV and videos
$url sport1.de
$type live, vod
"""

import re

from streamlink.plugin import Plugin, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream
from streamlink.stream.http import HTTPStream


@pluginmatcher(
    re.compile(r"https?://www\.sport1\.de/tv-video/(?:tv|stream|video)"),
)
class Sport1(Plugin):
    _schema_player = validate.Schema(
        validate.parse_html(),
        validate.xml_xpath(".//div[@id='sport1-video-player'][1]"),
        validate.none_or_all(
            validate.get(0),
            validate.union_get("data-src", "data-video-data"),
        ),
    )
    _schema_video_data = validate.Schema(
        validate.parse_json(),
        {
            "transformations": [
                {
                    "height": int,
                    "streamingUrl": validate.url(),
                },
            ],
        },
        validate.get("transformations"),
    )

    def _get_streams(self):
        player_data = self.session.http.get(
            self.url,
            schema=self._schema_player,
        )
        if not player_data:
            return

        hls_url, video_data = player_data

        if hls_url:
            return HLSStream.parse_variant_playlist(self.session, hls_url)

        if not video_data or video_data == "[]":
            return

        sources = self._schema_video_data.validate(video_data)

        return {f"{source['height']}p": HTTPStream(self.session, source["streamingUrl"]) for source in sources}


__plugin__ = Sport1
