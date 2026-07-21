"use client";

import { useState, useRef, useCallback } from "react";

function formatarDuracao(segundos: number): string {
  const horas = Math.floor(segundos / 3600);
  const minutos = Math.floor((segundos % 3600) / 60);
  const segs = segundos % 60;
  if (horas > 0) {
    return `${horas}:${String(minutos).padStart(2, "0")}:${String(segs).padStart(2, "0")}`;
  }
  return `${minutos}:${String(segs).padStart(2, "0")}`;
}

function formatarVelocidade(bytes: number): string {
  if (!bytes) return "";
  const megaBytes = (bytes / 1048576).toFixed(1);
  return `${megaBytes} MB/s`;
}

type ViewMode = "form" | "info" | "progress" | "result" | "error";

export default function DownloadApp() {
  const [url, setUrl] = useState("");
  const [viewMode, setViewMode] = useState<ViewMode>("form");
  const [analyzing, setAnalyzing] = useState(false);
  const [downloading, setDownloading] = useState(false);

  const [titulo, setTitulo] = useState("");
  const [miniatura, setMiniatura] = useState("");
  const [duracao, setDuracao] = useState(0);

  const [qualidade, setQualidade] = useState("1");
  const [opcaoSalvar, setOpcaoSalvar] = useState("1");
  const [caminhoPersonalizado, setCaminhoPersonalizado] = useState("");

  const [progresso, setProgresso] = useState(0);
  const [statusText, setStatusText] = useState("");
  const [velocidade, setVelocidade] = useState(0);
  const [tituloProgresso, setTituloProgresso] = useState("");

  const [resultadoArquivo, setResultadoArquivo] = useState("");
  const [erroMsg, setErroMsg] = useState("");

  const idTarefaRef = useRef<string | null>(null);
  const intervaloRef = useRef<NodeJS.Timeout | null>(null);

  const mostrarErro = useCallback((msg: string) => {
    setErroMsg(msg);
    setViewMode("error");
    setDownloading(false);
  }, []);

  const handleAnalisar = async (e: React.FormEvent) => {
    e.preventDefault();
    const urlTrim = url.trim();
    if (!urlTrim) return;

    setAnalyzing(true);
    try {
      const res = await fetch("/api/formatos", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ url: urlTrim }),
      });
      const dados = await res.json();

      if (dados.erro) {
        mostrarErro(dados.erro);
        return;
      }

      setTitulo(dados.titulo || "Video");
      setMiniatura(dados.miniatura || "");
      setDuracao(dados.duracao || 0);
      setViewMode("info");
    } catch {
      mostrarErro(
        "Nao foi possivel analisar essa URL. Verifique se o link esta correto e tente novamente."
      );
    } finally {
      setAnalyzing(false);
    }
  };

  const verificarProgresso = useCallback(
    (idTarefa: string) => {
      if (intervaloRef.current) clearInterval(intervaloRef.current);

      intervaloRef.current = setInterval(async () => {
        try {
          const res = await fetch(`/api/status/${idTarefa}`);
          const dados = await res.json();

          setTituloProgresso(dados.titulo || "Baixando...");
          setProgresso(dados.progresso || 0);

          let texto = "";
          if (dados.status === "iniciando") texto = "Preparando download...";
          else if (dados.status === "baixando") texto = "Baixando arquivo...";
          else if (dados.status === "processando") texto = "Processando arquivo...";
          else if (dados.status === "concluido") texto = "Pronto!";
          setStatusText(texto);

          if (dados.velocidade) setVelocidade(dados.velocidade);

          if (dados.status === "concluido") {
            if (intervaloRef.current) clearInterval(intervaloRef.current);
            const nomeArquivo =
              dados.nome_arquivo?.split("/").pop() || "arquivo";
            setResultadoArquivo(nomeArquivo);
            setViewMode("result");
            setDownloading(false);
          } else if (dados.status === "erro") {
            if (intervaloRef.current) clearInterval(intervaloRef.current);
            mostrarErro(dados.erro || "Erro desconhecido no download.");
          }
        } catch {
          if (intervaloRef.current) clearInterval(intervaloRef.current);
          mostrarErro("Erro ao verificar o progresso do download.");
        }
      }, 1000);
    },
    [mostrarErro]
  );

  const handleBaixar = async () => {
    const urlTrim = url.trim();
    if (!urlTrim) return;

    setDownloading(true);
    try {
      const res = await fetch("/api/baixar", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          url: urlTrim,
          qualidade,
          opcao_salvar: opcaoSalvar,
          caminho_personalizado: caminhoPersonalizado,
        }),
      });
      const dados = await res.json();

      if (dados.erro) {
        mostrarErro(dados.erro);
        return;
      }

      idTarefaRef.current = dados.id_tarefa;
      setViewMode("progress");
      setProgresso(0);
      setStatusText("Preparando download...");
      setTituloProgresso("Baixando...");
      verificarProgresso(dados.id_tarefa);
    } catch {
      mostrarErro(
        "Nao foi possivel iniciar o download. Tente novamente em alguns instantes."
      );
    }
  };

  const handleNovoDownload = () => {
    setUrl("");
    setViewMode("form");
  };

  const handleTentarNovamente = () => {
    setViewMode("form");
  };

  return (
    <div className="container">
      <header>
        <div className="logo">
          <h1>BaixaAqui</h1>
          <p className="tagline">
            Baixe videos e musicas de qualquer plataforma online
          </p>
        </div>
        <nav className="nav-links">
          <a href="#como-funciona">Como Funciona</a>
          <a href="#plataformas">Plataformas</a>
          <a href="#faq">Duvidas</a>
        </nav>
      </header>

      <main>
        <section className="hero">
          <h2>Como baixar videos da internet?</h2>
          <p>Cole a URL do video, escolha a qualidade e baixe. Simples assim.</p>
        </section>

        <div className="download-box">
          {/* Form de URL */}
          <form onSubmit={handleAnalisar}>
            <div className="input-group">
              <input
                type="url"
                value={url}
                onChange={(e) => setUrl(e.target.value)}
                placeholder="Cole o link do video aqui... (ex: https://www.youtube.com/watch?v=...)"
                required
              />
              <button type="submit" disabled={analyzing}>
                {analyzing ? "Analisando..." : "Analisar"}
              </button>
            </div>
          </form>

          {/* Info do video */}
          {viewMode === "info" && (
            <div className="video-info">
              <div className="video-preview">
                {miniatura && (
                  <img src={miniatura} alt="Miniatura do video" />
                )}
                <div className="video-details">
                  <h3>{titulo}</h3>
                  <p>{duracao ? formatarDuracao(duracao) : ""}</p>
                </div>
              </div>

              <div className="options-section">
                <h4>Formato de saida</h4>
                <div className="quality-options">
                  {[
                    { value: "1", label: "MP3", desc: "Extrair apenas o audio" },
                    { value: "2", label: "Video", desc: "Video com audio" },
                    { value: "3", label: "HD", desc: "Melhor qualidade" },
                  ].map((opt) => (
                    <label
                      key={opt.value}
                      className={`option-card ${qualidade === opt.value ? "active" : ""}`}
                    >
                      <input
                        type="radio"
                        name="qualidade"
                        value={opt.value}
                        checked={qualidade === opt.value}
                        onChange={(e) => setQualidade(e.target.value)}
                      />
                      <div className="option-content">
                        <span className="option-label">{opt.label}</span>
                        <span className="option-desc">{opt.desc}</span>
                      </div>
                    </label>
                  ))}
                </div>
              </div>

              <div className="options-section">
                <h4>Local de salvamento</h4>
                <div className="save-options">
                  <select
                    value={opcaoSalvar}
                    onChange={(e) => setOpcaoSalvar(e.target.value)}
                  >
                    <option value="1">Pasta de downloads do servidor</option>
                    <option value="2">Downloads do Android</option>
                    <option value="3">SD Card</option>
                    <option value="4">Caminho personalizado</option>
                  </select>
                  {opcaoSalvar === "4" && (
                    <input
                      type="text"
                      value={caminhoPersonalizado}
                      onChange={(e) => setCaminhoPersonalizado(e.target.value)}
                      placeholder="Digite o caminho completo da pasta..."
                    />
                  )}
                </div>
              </div>

              <button
                type="button"
                className="btn-download"
                onClick={handleBaixar}
                disabled={downloading}
              >
                {downloading ? "Preparando download..." : "Baixar Agora"}
              </button>
            </div>
          )}

          {/* Progresso */}
          {viewMode === "progress" && (
            <div className="progress-area">
              <div className="progress-info">
                <p>{tituloProgresso}</p>
                <p>{statusText}</p>
              </div>
              <div className="progress-bar-container">
                <div
                  className="progress-bar"
                  style={{ width: `${progresso}%` }}
                >
                  <span>{progresso}%</span>
                </div>
              </div>
              {velocidade > 0 && (
                <p className="progress-detail">
                  {formatarVelocidade(velocidade)}
                </p>
              )}
            </div>
          )}

          {/* Resultado */}
          {viewMode === "result" && (
            <div className="result-area">
              <div className="result-success">
                <h3>Download Pronto!</h3>
                <p>Seu arquivo &quot;{resultadoArquivo}&quot; esta pronto para download.</p>
                <a
                  href={`/api/baixar-arquivo/${idTarefaRef.current}`}
                  className="btn-save"
                  download
                >
                  Baixar Arquivo
                </a>
                <button
                  type="button"
                  className="btn-new"
                  onClick={handleNovoDownload}
                >
                  Baixar Outro Video
                </button>
              </div>
            </div>
          )}

          {/* Erro */}
          {viewMode === "error" && (
            <div className="error-area">
              <div className="result-error">
                <h3>Algo deu errado</h3>
                <p>{erroMsg}</p>
                <button
                  type="button"
                  className="btn-new"
                  onClick={handleTentarNovamente}
                >
                  Tentar Novamente
                </button>
              </div>
            </div>
          )}
        </div>

        <section id="como-funciona" className="info-section">
          <h2>Como funciona o BaixaAqui?</h2>
          <div className="steps">
            <div className="step">
              <span className="step-number">1</span>
              <h4>Cole o link</h4>
              <p>
                Copie a URL do video que voce quer baixar e cole no campo acima
              </p>
            </div>
            <div className="step">
              <span className="step-number">2</span>
              <h4>Escolha o formato</h4>
              <p>
                Selecione se quer baixar como MP3 (musica) ou MP4 (video)
              </p>
            </div>
            <div className="step">
              <span className="step-number">3</span>
              <h4>Baixe</h4>
              <p>Clique em baixar e aguarde o arquivo ficar pronto</p>
            </div>
          </div>
        </section>

        <section id="plataformas" className="info-section">
          <h2>Plataformas suportadas</h2>
          <p className="section-desc">
            O BaixaAqui funciona com praticamente qualquer site de videos e
            musicas da internet.
          </p>
          <div className="platforms-grid">
            {[
              "YouTube",
              "TikTok",
              "Instagram",
              "Twitter / X",
              "Facebook",
              "Reddit",
              "Vimeo",
              "Twitch",
            ].map((p) => (
              <div key={p} className="platform-item">
                {p}
              </div>
            ))}
          </div>
        </section>

        <section className="info-section">
          <h2>Por que usar o BaixaAqui?</h2>
          <div className="benefits">
            <div className="benefit">
              <h4>100% Gratuito</h4>
              <p>
                Nao cobramos nada para usar. Baixe quantos videos quiser sem
                limite.
              </p>
            </div>
            <div className="benefit">
              <h4>Sem cadastro</h4>
              <p>
                Nao precisa criar conta ou fornecer dados pessoais. Cole o link
                e baixe.
              </p>
            </div>
            <div className="benefit">
              <h4>Sem anuncios</h4>
              <p>
                Interface limpa sem pop-ups ou anuncios que atrapalham o uso.
              </p>
            </div>
            <div className="benefit">
              <h4>Qualidade original</h4>
              <p>
                Baixe o video na melhor qualidade disponivel no site de origem.
              </p>
            </div>
          </div>
        </section>

        <section id="faq" className="info-section">
          <h2>Perguntas frequentes</h2>
          <div className="faq-list">
            <div className="faq-item">
              <h4>Funciona no celular?</h4>
              <p>
                Sim. O BaixaAqui funciona em qualquer dispositivo com navegador
                - celular, tablet ou computador.
              </p>
            </div>
            <div className="faq-item">
              <h4>Preciso instalar algo?</h4>
              <p>
                Nao. O servico funciona 100% online, sem necessidade de
                instalar programas ou extensoes.
              </p>
            </div>
            <div className="faq-item">
              <h4>Quais formatos posso baixar?</h4>
              <p>
                Videos em MP4 (ate HD) e audios em MP3. Voce escolhe antes de
                baixar.
              </p>
            </div>
            <div className="faq-item">
              <h4>Tem limite de downloads?</h4>
              <p>
                Nao. Voce pode baixar quantos videos quiser, nao existe limite
                diario ou mensal.
              </p>
            </div>
            <div className="faq-item">
              <h4>Meus dados estao seguros?</h4>
              <p>
                Sim. Nos nao armazenamos seus dados nem monitoramos seus
                downloads. Tudo e processado em tempo real.
              </p>
            </div>
          </div>
        </section>
      </main>

      <footer>
        <div className="footer-content">
          <p className="footer-brand">BaixaAqui</p>
          <p className="footer-desc">
            Ferramenta online para download de videos e musicas. Use de forma
            responsavel e respeite os direitos autorais do conteudo.
          </p>
          <div className="footer-links">
            <a href="#como-funciona">Como Funciona</a>
            <a href="#plataformas">Plataformas</a>
            <a href="#faq">Duvidas</a>
          </div>
          <p className="footer-copy">2025 BaixaAqui. Todos os direitos reservados.</p>
        </div>
      </footer>
    </div>
  );
}
