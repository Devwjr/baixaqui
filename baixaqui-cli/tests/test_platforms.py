import unittest

from baixaqui.platforms import (
    check_yt_dlp,
    get_default_download_dir,
    get_runtime_js,
    get_so,
    get_terminal_width,
    get_yt_dlp_path,
)


class TestPlataformas(unittest.TestCase):
    def test_get_so(self):
        self.assertIn(get_so(), {"windows", "mac", "linux"})

    def test_pasta_padrao_existe(self):
        pasta = get_default_download_dir()
        self.assertTrue(pasta.exists())
        self.assertTrue(pasta.is_dir())

    def test_caminho_yt_dlp(self):
        self.assertTrue(get_yt_dlp_path())

    def test_largura_terminal(self):
        largura = get_terminal_width()
        self.assertIsInstance(largura, int)
        self.assertGreater(largura, 0)

    def test_runtime_js_retorna_algo(self):
        self.assertIn(get_runtime_js(), {"deno", "node", "nenhum"})

    def test_check_yt_dlp_bool(self):
        self.assertIsInstance(check_yt_dlp(), bool)


if __name__ == "__main__":
    unittest.main()
