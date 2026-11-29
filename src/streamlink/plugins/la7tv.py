"""
$description Autonomous TV channel for the Region of Murcia, Spain. Owned by Televisión Autonómica de Murcia, S.A.
$url la7tv.es
$type live, vod
"""

import re
from urllib.parse import parse_qsl, urlparse

from streamlink.plugin import Plugin, pluginmatcher
from streamlink.plugin.api import validate
from streamlink.stream.hls import HLSStream
from streamlink.utils.url import update_scheme


@pluginmatcher(
    re.compile(r"https?://(?:www\.)?la7tv\.es/"),
)
class La7TV(Plugin):
    def _get_streams(self):
        script_url = self.session.http.get(
            self.url,
            schema=validate.Schema(
                validate.parse_html(),
                validate.xml_xpath_string(
                    ".//*[contains(@class,'video-container')][1]/script[contains(@src,'token=')][1]/@src",
                ),
                validate.none_or_all(
                    validate.url(),
                ),
            ),
        )
        if (
            not script_url
            or not (token := dict(parse_qsl(urlparse(script_url).query)).get("token", ""))
        ):  # fmt: skip
            return None

        hls_url = self.session.http.get(
            script_url,
            schema=validate.Schema(
                re.compile(r"src:\s*(?P<q>[\"'])(?P<url>.+\.m3u8.*)(?P=q)"),
                validate.none_or_all(
                    validate.get("url"),
                    validate.url(path=validate.endswith(".m3u8")),
                ),
            ),
        )
        if not hls_url:
            return None

        hls_url = update_scheme("https://", hls_url)
        token_key = "auth_token" if "live" in urlparse(hls_url).netloc else "token"

        return HLSStream.parse_variant_playlist(
            self.session,
            hls_url,
            params={
                token_key: token,
            },
        )


__plugin__ = La7TV
