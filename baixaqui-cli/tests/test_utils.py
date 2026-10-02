import unittest

from baixaqui.utils import eh_url, formatar_duracao, formatar_tamanho


class TestFormatarDuracao(unittest.TestCase):
    def test_segundos(self):
        self.assertEqual(formatar_duracao(0), "0:00")
        self.assertEqual(formatar_duracao(59), "0:59")

    def test_minutos(self):
        self.assertEqual(formatar_duracao(60), "1:00")
        self.assertEqual(formatar_duracao(125), "2:05")

    def test_horas(self):
        self.assertEqual(formatar_duracao(3600), "1:00:00")
        self.assertEqual(formatar_duracao(3725), "1:02:05")


class TestFormatarTamanho(unittest.TestCase):
    def test_none(self):
        self.assertEqual(formatar_tamanho(None), "Tamanho desconhecido")
        self.assertEqual(formatar_tamanho(0), "Tamanho desconhecido")

    def test_kb(self):
        self.assertEqual(formatar_tamanho(512 * 1024), "512 KB")

    def test_mb(self):
        self.assertEqual(formatar_tamanho(10 * 1024 * 1024), "10.0 MB")

    def test_gb(self):
        self.assertEqual(formatar_tamanho(2 * 1024 * 1024 * 1024), "2.0 GB")


class TestEhUrl(unittest.TestCase):
    def test_validas(self):
        self.assertTrue(eh_url("https://www.youtube.com/watch?v=abc"))
        self.assertTrue(eh_url("  http://example.com  "))

    def test_invalidas(self):
        self.assertFalse(eh_url(""))
        self.assertFalse(eh_url("youtube.com/watch?v=abc"))
        self.assertFalse(eh_url("ftp://example.com"))
        self.assertFalse(eh_url("cole a url aqui"))


if __name__ == "__main__":
    unittest.main()
