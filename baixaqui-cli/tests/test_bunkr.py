import unittest
from pathlib import Path

from baixaqui.bunkr import (
    _eh_rate_limit,
    _esperar_throttle,
    _nome_seguro,
    _tamanho_card,
    is_bunkr_album_url,
    is_bunkrsearch_album_url,
)


class TestDeteccaoUrl(unittest.TestCase):
    def test_bunkrsearch_album(self):
        self.assertTrue(is_bunkrsearch_album_url("https://bunkrsearch.com/albums/iZmFhWLJ"))
        self.assertTrue(is_bunkrsearch_album_url("https://bunkrsearch.com/albums/abc123/"))
        self.assertFalse(is_bunkrsearch_album_url("https://bunkrsearch.com/f/abc123"))
        self.assertFalse(is_bunkrsearch_album_url("https://outro.com/albums/abc123"))

    def test_bunkr_album(self):
        self.assertTrue(is_bunkr_album_url("https://bunkr.cr/a/abc123"))
        self.assertTrue(is_bunkr_album_url("https://www.bunkr.site/a/abc123"))
        self.assertFalse(is_bunkr_album_url("https://bunkr.cr/f/abc123"))
        self.assertFalse(is_bunkrsearch_album_url("https://bunkr.cr/a/abc123"))


class TestNomeSeguro(unittest.TestCase):
    def test_remove_separadores(self):
        self.assertEqual(_nome_seguro("a/b/c.mp4"), "c.mp4")
        self.assertEqual(_nome_seguro('a<>:"|?*.mp4'), "a_______.mp4")

    def test_fallback_vazio(self):
        self.assertEqual(_nome_seguro("..."), "arquivo-bunkr")
        self.assertEqual(_nome_seguro(""), "arquivo-bunkr")


class TestTamanhoCard(unittest.TestCase):
    def test_mb(self):
        self.assertEqual(_tamanho_card("100 MB"), int(100 * 1024**2))

    def test_gb(self):
        self.assertEqual(_tamanho_card("1.5 GB"), int(1.5 * 1024**3))

    def test_virgula_milhar(self):
        # Bunkr usa ponto como decimal ("115.79 MB"); virgula = milhar.
        self.assertEqual(_tamanho_card("1,157 MB"), int(1157 * 1024**2))

    def test_ponto_decimal(self):
        self.assertEqual(_tamanho_card("115.79 MB"), int(115.79 * 1024**2))

    def test_sem_tamanho(self):
        self.assertIsNone(_tamanho_card("sem numero aqui"))


class TestRateLimit(unittest.TestCase):
    def _exc(self, texto):
        return type("E", (Exception,), {})(texto)

    def test_detecta_403_503_429(self):
        for texto in (
            "HTTP Error 403: Forbidden",
            "HTTP Error 503: Service Unavailable",
            "HTTP Error 429: Too Many Requests",
        ):
            self.assertTrue(_eh_rate_limit(self._exc(texto)), texto)

    def test_ignora_erro_comum(self):
        for texto in ("HTTP Error 404: Not Found", "timeout", "DNS falhou"):
            self.assertFalse(_eh_rate_limit(self._exc(texto)), texto)


class TestThrottle(unittest.TestCase):
    def test_espaca_pedidos(self):
        """4 pedidos devem ser separados pelo intervalo minimo configurado."""
        import time

        from baixaqui import bunkr

        if bunkr._INTERVALO_MINIMO <= 0:
            self.skipTest("throttle desabilitado via BAIXAQUI_THROTTLE")

        t0 = time.monotonic()
        momentos = []
        for _ in range(3):
            bunkr._esperar_throttle()
            momentos.append(time.monotonic() - t0)

        deltas = [momentos[i + 1] - momentos[i] for i in range(len(momentos) - 1)]
        for d in deltas:
            self.assertGreaterEqual(d, bunkr._INTERVALO_MINIMO - 0.05)


if __name__ == "__main__":
    unittest.main()
