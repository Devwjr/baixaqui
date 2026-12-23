import unittest
from pathlib import Path

from baixaqui.compressor import (
    PRESETS_AUDIO,
    PRESETS_VIDEO,
    _escala_para,
    classificar,
    coletar_arquivos,
    montar_cmd_audio,
    montar_cmd_video,
    resumo,
)


class TestPresets(unittest.TestCase):
    def test_tres_presets(self):
        self.assertEqual(set(PRESETS_VIDEO), {"leve", "balanceado", "forte"})

    def test_crf_cresce_com_agressividade(self):
        """Mais agressivo = CRF maior = arquivo menor."""
        crfs = [PRESETS_VIDEO[p]["crf"] for p in ("leve", "balanceado", "forte")]
        self.assertEqual(crfs, sorted(crfs))
        self.assertEqual(len(set(crfs)), 3)

    def test_audio_por_preset(self):
        self.assertEqual(set(PRESETS_AUDIO), set(PRESETS_VIDEO))
        for k, v in PRESETS_AUDIO.items():
            self.assertTrue(v.endswith("k"), f"preset {k} sem bitrate valido")


class TestClassificar(unittest.TestCase):
    def test_video(self):
        for ext in (".mp4", ".mkv", ".webm", ".MOV"):
            self.assertEqual(classificar(Path(f"a{ext}")), "video")

    def test_audio(self):
        for ext in (".mp3", ".m4a", ".opus", ".FLAC"):
            self.assertEqual(classificar(Path(f"a{ext}")), "audio")

    def test_outro(self):
        for ext in (".txt", ".zip", ".jpg", ""):
            self.assertEqual(classificar(Path(f"a{ext}")), "outro")


class TestEscala(unittest.TestCase):
    def test_nao_aumenta(self):
        # menor que o cap: nao gera filtro
        self.assertIsNone(_escala_para(640, 480, 1280))
        self.assertIsNone(_escala_para(1280, 720, 1280))

    def test_reduz_landscape(self):
        self.assertEqual(_escala_para(1920, 1080, 1280), "scale=1280:-2")

    def test_reduz_portrait(self):
        self.assertEqual(_escala_para(720, 1920, 1280), "scale=-2:1280")

    def test_nunca_upscale(self):
        # 4k reduz para o cap, nunca o contrario
        self.assertEqual(_escala_para(3840, 2160, 854), "scale=854:-2")


class TestMontarCmd(unittest.TestCase):
    def test_video_basico(self):
        cmd = montar_cmd_video(
            Path("in.mp4"), Path("out.mp4"),
            PRESETS_VIDEO["balanceado"], "h264",
            {"largura": 1920, "altura": 1080, "tem_audio": True},
        )
        self.assertIn("libx264", cmd)
        self.assertIn("-crf", cmd)
        self.assertIn("-vf", cmd)
        self.assertIn("scale=1280:-2", cmd)
        self.assertIn("+faststart", cmd)
        self.assertEqual(cmd[-1], "out.mp4")

    def test_h265_compensa_crf(self):
        cmd124 = montar_cmd_video(Path("i.mp4"), Path("o.mp4"),
                                   PRESETS_VIDEO["forte"], "h264", {})
        cmd265 = montar_cmd_video(Path("i.mp4"), Path("o.mp4"),
                                   PRESETS_VIDEO["forte"], "h265", {})
        self.assertIn("libx265", cmd265)
        crf264 = int(cmd124[cmd124.index("-crf") + 1])
        crf265 = int(cmd265[cmd265.index("-crf") + 1])
        self.assertLess(crf265, crf264)

    def test_video_sem_audio_an(self):
        cmd = montar_cmd_video(Path("i.mp4"), Path("o.mp4"),
                               PRESETS_VIDEO["leve"], "h264",
                               {"tem_audio": False})
        self.assertIn("-an", cmd)

    def test_audio_codec_por_extensao(self):
        cmd = montar_cmd_audio(Path("a.mp3"), Path("a_out.mp3"), "128k")
        self.assertIn("libmp3lame", cmd)
        cmd2 = montar_cmd_audio(Path("a.m4a"), Path("a_out.m4a"), "128k")
        self.assertIn("aac", cmd2)


class TestColetar(unittest.TestCase):
    def test_arquivo_unico(self):
        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".mp4") as f:
            res = coletar_arquivos(Path(f.name))
            self.assertEqual(len(res), 1)

    def test_inexistente(self):
        self.assertEqual(coletar_arquivos(Path("/nao/existe/abc")), [])

    def test_pula_compressed_e_ocultos(self):
        import tempfile
        with tempfile.TemporaryDirectory() as d:
            base = Path(d)
            (base / "a.mp4").write_bytes(b"x")
            (base / "b_compressed.mp4").write_bytes(b"x")
            (base / ".oculto.mp4").write_bytes(b"x")
            (base / "sub").mkdir()
            (base / "sub" / "c.txt").write_bytes(b"x")
            res = coletar_arquivos(base)
            nomes = {p.name for p in res}
            self.assertEqual(nomes, {"a.mp4", "c.txt"})


class TestResumo(unittest.TestCase):
    def test_calcula_poupanca(self):
        resultados = [
            {"antes": 100, "depois": 50, "status": "ok"},
            {"antes": 100, "depois": None, "status": "ignorado (x)"},
            {"antes": 100, "depois": None, "status": "sem ganho (x)"},
            {"antes": 100, "depois": None, "status": "erro: y"},
        ]
        tot = resumo(resultados)
        self.assertEqual(tot["total"], 4)
        self.assertEqual(tot["ok"], 1)
        self.assertEqual(tot["pulados"], 1)
        self.assertEqual(tot["sem_ganho"], 1)
        self.assertEqual(tot["erros"], 1)
        # so o processado entra na poupanca de processados
        self.assertEqual(tot["poupanca_processados"], 50.0)

    def test_vazio(self):
        tot = resumo([])
        self.assertEqual(tot["total"], 0)
        self.assertEqual(tot["poupanca"], 0)


if __name__ == "__main__":
    unittest.main()
