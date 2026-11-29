from streamlink.plugins.la7tv import La7TV
from tests.plugins import PluginCanHandleUrl


class TestPluginCanHandleUrlLa7TV(PluginCanHandleUrl):
    __plugin__ = La7TV

    should_match = [
        "https://www.la7tv.es/a-la-carta/7tv-en-directo/20220810150726000939.html",
        "https://www.la7tv.es/a-la-carta/a-la-carta-informativos/informativo-manana/7-noticias-edicion-matinal-3a-parte-27-11-2026/20261127202841076328.html",
        "https://www.la7tv.es/a-la-carta/entretenimiento/murcia-conecta/pmcw07525tok-wmv/20261129105402076365.html",
        "https://www.la7tv.es/a-la-carta/eventos-deportivos-especiales/u26021301t-wmv/20260214115847065000.html",
    ]
