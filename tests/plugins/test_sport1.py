from streamlink.plugins.sport1 import Sport1
from tests.plugins import PluginCanHandleUrl


class TestPluginCanHandleUrlSport1(PluginCanHandleUrl):
    __plugin__ = Sport1

    should_match = [
        "https://www.sport1.de/tv-video/tv",
        "https://www.sport1.de/tv-video/stream/darts-wm-2027-live-1-runde__2378295",
        "https://www.sport1.de/tv-video/video/erstmals-mit-sportpsychologe-wenig-ueber-seinen-wm-plan__0369a14e-a11a-4620-ad2b-9a650ca7ae25",
    ]
