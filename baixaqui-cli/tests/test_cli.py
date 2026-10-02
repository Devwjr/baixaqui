import unittest

from click.testing import CliRunner

from baixaqui import __version__
from baixaqui.cli import cli
from baixaqui.platforms import check_yt_dlp


class TestCli(unittest.TestCase):
    def setUp(self):
        self.runner = CliRunner()

    def test_help(self):
        result = self.runner.invoke(cli, ["--help"])
        self.assertEqual(result.exit_code, 0)
        for cmd in ("dl", "info", "check", "interactive"):
            self.assertIn(cmd, result.output)

    def test_version(self):
        result = self.runner.invoke(cli, ["--version"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn(__version__, result.output)

    def test_dl_url_invalida(self):
        if not check_yt_dlp():
            self.skipTest("yt-dlp nao instalado")
        result = self.runner.invoke(cli, ["dl", "nao-e-url"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("URL invalida", result.output)

    def test_check(self):
        if not check_yt_dlp():
            self.skipTest("yt-dlp nao instalado")
        result = self.runner.invoke(cli, ["check"])
        self.assertEqual(result.exit_code, 0)
        self.assertIn("Dependencias", result.output)
        self.assertIn("yt-dlp", result.output)

    def test_info_url_invalida(self):
        """URL que nao existe: precisa falhar com mensagem curta, nao traceback."""
        if not check_yt_dlp():
            self.skipTest("yt-dlp nao instalado")
        result = self.runner.invoke(cli, ["info", "https://example.com/nao-existe-9d8f7"])
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("Traceback", result.output)


if __name__ == "__main__":
    unittest.main()
