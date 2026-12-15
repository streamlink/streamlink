from streamlink.plugins.sport1 import Sport1
from tests.plugins import PluginCanHandleUrl


class TestPluginCanHandleUrlSport1(PluginCanHandleUrl):
    __plugin__ = Sport1

    should_match = [
        "https://www.sport1.de/tv-video/tv",
        "https://www.sport1.de/tv-video/stream/darts-wm-2027-live-1-runde__2378295",
        "https://www.sport1.de/tv-video/video/erstmals-mit-sportpsychologe-wenig-ueber-seinen-wm-plan__0369a14e-a11a-4620-ad2b-9a650ca7ae25",
        "https://www.sport1.de/news/wintersport/skispringen/2026/12/vierschanzentournee-bittere-folgen-fur-deutschland",
        "https://sport1.de/tv-video/video/vincent-kompany-kann-fuer-die-krise-nichts__dbbd1ae8-f7bd-428b-a3ae-a52ea0903c58",
        "https://www.sport1.de/tv-video/video/ps-profis-sidneys-autocheck-und-ferry-staffel-2-folge-9-i-porsche-993-turbo__1b195487-04e4-44dc-a487-0928c04c7ae9",
    ]
