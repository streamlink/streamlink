from streamlink.plugins.lnk import LNK
from tests.plugins import PluginCanHandleUrl


class TestPluginCanHandleUrlLNK(PluginCanHandleUrl):
    __plugin__ = LNK

    should_match = [
        ("live", "https://go.lnk.lt/live-tv/labas-vakaras-lietuva/live-_____lnk/player"),
        ("live", "https://go.lnk.lt/live-tv/csi-niujorkas/live-_____btv/player"),
        ("live", "https://go.lnk.lt/live-tv/pirmieji-pasimatymai/live-_____tv1/player"),
        ("live", "https://go.lnk.lt/live-tv/policija-24-7/live-info_tv/player"),
        ("live", "https://go.lnk.lt/live-tv/pa2kim/live-_____2tv/player"),
    ]

    should_not_match = [
        "https://lnk.lt/",
        "https://go.lnk.lt/",
        # VOD content is DRM-protected and thus not suppored
        "https://go.lnk.lt/series/receptas-su-istorija/season-2/receptas-su-istorija-6-laida/vod-Receptas_su_istorija-s2e6/player",
    ]
