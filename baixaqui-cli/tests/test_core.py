import unittest

from baixaqui.core import QUALIDADES, extrair_erro, get_base_args


class TestQualidades(unittest.TestCase):
    def test_tres_opcoes(self):
        self.assertEqual(set(QUALIDADES), {"1", "2", "3"})

    def test_labels(self):
        self.assertEqual(QUALIDADES["1"]["label"], "MP3")
        self.assertEqual(QUALIDADES["2"]["label"], "MP4")
        self.assertEqual(QUALIDADES["3"]["label"], "MP4 HD")

    def test_mp3_extrai_audio(self):
        args = QUALIDADES["1"]["args"]
        self.assertIn("-x", args)
        self.assertIn("mp3", args)

    def test_video_usa_fallback_bv_ba(self):
        """Nem todo video tem formato progressivo: seletor precisa de fallback."""
        for key in ("2", "3"):
            args = QUALIDADES[key]["args"]
            sel = args[args.index("-f") + 1]
            self.assertIn("bv*", sel, f"qualidade {key} sem fallback de video+audio")
            self.assertTrue(sel.endswith("/b"), f"qualidade {key} sem fallback final 'b'")

    def test_video_merge_para_mp4(self):
        for key in ("2", "3"):
            self.assertIn("--merge-output-format", QUALIDADES[key]["args"])


class TestBaseArgs(unittest.TestCase):
    def test_argumentos_basicos(self):
        args = get_base_args()
        self.assertIn("--no-playlist", args)
        self.assertIn("--geo-bypass", args)
        self.assertIn("--user-agent", args)
        self.assertEqual(args.count("--no-playlist"), 1)


class TestExtrairErro(unittest.TestCase):
    def test_pega_linha_de_erro(self):
        stderr = (
            "WARNING: alguma coisa\n"
            "[youtube] baixando pagina\n"
            "ERROR: Requested format is not available.\n"
        )
        self.assertEqual(extrair_erro(stderr), "Requested format is not available.")

    def test_ultima_linha_quando_nao_tem_error(self):
        stderr = "WARNING: a\nWARNING: b\nfalhou feio"
        self.assertEqual(extrair_erro(stderr), "falhou feio")

    def test_vazio(self):
        self.assertEqual(extrair_erro(""), "Erro desconhecido")

    def test_prefixo_error_removido(self):
        stderr = "ERROR: HTTP Error 403: Forbidden"
        self.assertNotIn("ERROR:", extrair_erro(stderr))


if __name__ == "__main__":
    unittest.main()
