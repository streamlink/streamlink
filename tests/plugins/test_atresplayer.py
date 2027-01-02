from unittest.mock import MagicMock, Mock

import pytest
import requests

from streamlink.plugins.atresplayer import AtresPlayer, AtresPlayerCDNAdapter
from streamlink.session.http import SSLContextAdapter
from tests.plugins import PluginCanHandleUrl


class TestPluginCanHandleUrlAtresPlayer(PluginCanHandleUrl):
    __plugin__ = AtresPlayer

    should_match = [
        "https://www.atresplayer.com/directos/antena3/",
        "https://www.atresplayer.com/directos/lasexta/",
        "https://www.atresplayer.com/directos/antena3-internacional/",
    ]

    should_not_match = [
        "https://www.atresplayer.com/flooxer/programas/unas/temporada-1/dario-eme-hache-sindy-takanashi-entrevista_123/",
    ]


class TestAtresPlayer:
    @pytest.mark.parametrize(
        ("url", "expected"),
        [
            ("http://www.atresplayer.com/directos/antena3", "https://www.atresplayer.com/directos/antena3/"),
            ("http://www.atresplayer.com/directos/antena3/", "https://www.atresplayer.com/directos/antena3/"),
            ("https://www.atresplayer.com/directos/antena3", "https://www.atresplayer.com/directos/antena3/"),
            ("https://www.atresplayer.com/directos/antena3/", "https://www.atresplayer.com/directos/antena3/"),
        ],
    )
    def test_url(self, url, expected):
        plugin = AtresPlayer(Mock(), url)
        assert plugin.url == expected


class TestAtresPlayerCDNAdapter:
    def test_refresh_token_on_492(self, monkeypatch: pytest.MonkeyPatch, session):
        token_version = [1]
        sent_urls: list[str] = []

        def fake_send(self, request, *args, **kwargs):
            sent_urls.append(request.url)
            resp = requests.Response()
            resp.raw = MagicMock()
            resp.url = request.url
            if f"/TOKEN_{token_version[0]}/" not in request.url:
                resp.status_code = 492
                resp.headers["x-token-msg"] = "Token is incorrect, expected"
                resp.headers["x-served-by"] = "cache-mad-test"
                resp._content = b"492"
            else:
                resp.status_code = 200
                resp._content = b"OK"
            return resp

        def fetch_sources():
            src = f"https://atres-live.atresmedia.com/TOKEN_{token_version[0]}/dasht/live/antena3_usp/manifest.mpd"
            return {"sourcesLive": [("application/dash+xml", src)]}

        monkeypatch.setattr(SSLContextAdapter, "send", fake_send)

        adapter = AtresPlayerCDNAdapter(
            fetch_sources=fetch_sources,
            cdn_host="atres-live.atresmedia.com",
            initial_token="TOKEN_1",
        )

        # Normal request succeeds with TOKEN_1
        req = session.http.prepare_request(
            requests.Request("GET", "https://atres-live.atresmedia.com/TOKEN_1/dasht/live/antena3_usp/manifest.mpd"),
        )
        assert adapter.send(req).status_code == 200

        # Server rolls over to TOKEN_2 -> 492 refreshes token and retries
        token_version[0] = 2
        sent_urls.clear()
        req = session.http.prepare_request(
            requests.Request("GET", "https://atres-live.atresmedia.com/TOKEN_1/dasht/live/antena3_usp/manifest.mpd"),
        )
        assert adapter.send(req).status_code == 200
        assert sent_urls == [
            "https://atres-live.atresmedia.com/TOKEN_1/dasht/live/antena3_usp/manifest.mpd",
            "https://atres-live.atresmedia.com/TOKEN_2/dasht/live/antena3_usp/manifest.mpd",
        ]

        # Subsequent requests still holding TOKEN_1 are rewritten before hitting the wire
        sent_urls.clear()
        req = session.http.prepare_request(
            requests.Request("GET", "https://atres-live.atresmedia.com/TOKEN_1/dasht/live/antena3_usp/seg.dash"),
        )
        assert adapter.send(req).status_code == 200
        assert sent_urls == [
            "https://atres-live.atresmedia.com/TOKEN_2/dasht/live/antena3_usp/seg.dash",
        ]

        # Cooldown prevents infinite refresh loops if a fresh token also fails
        token_version[0] = 3
        sent_urls.clear()
        req = session.http.prepare_request(
            requests.Request("GET", "https://atres-live.atresmedia.com/TOKEN_1/dasht/live/antena3_usp/manifest.mpd"),
        )
        assert adapter.send(req).status_code == 492
        assert sent_urls == [
            "https://atres-live.atresmedia.com/TOKEN_2/dasht/live/antena3_usp/manifest.mpd",
        ]
