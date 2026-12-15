"""
$description sport1 live TV and videos
$url sport1.de
$type live, vod
$metadata id
$metadata category
$metadata title
"""

import re

from streamlink.plugin import Plugin, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream
from streamlink.stream.http import HTTPStream


@pluginmatcher(re.compile(r"https?://(?:www\.)?sport1\.de/"))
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
            validate.optional("id"): validate.any(str, None),
            validate.optional("title"): validate.any(str, None),
            validate.optional("headlineEditorial"): validate.any(str, None),
            validate.optional("tracking"): validate.none_or_all(
                {validate.optional("sport"): validate.any(str, None)},
                validate.get("sport"),
            ),
            "transformations": [
                {
                    "height": int,
                    "streamingUrl": validate.url(),
                },
            ],
        },
        validate.union_get("id", "title", "headlineEditorial", "tracking", "transformations"),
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

        self.id, title, editorial_title, self.category, sources = self._schema_video_data.validate(video_data)
        self.title = title or editorial_title

        return {f"{source['height']}p": HTTPStream(self.session, source["streamingUrl"]) for source in sources}


__plugin__ = Sport1
