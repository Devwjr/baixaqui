import { NextResponse } from "next/server";
import { obterTarefa } from "@/lib/tasks";
import fs from "fs";
import path from "path";

export async function GET(
  _request: Request,
  { params }: { params: { id: string } }
) {
  const { id } = params;
  const tarefa = obterTarefa(id);

  if (!tarefa || !tarefa.nome_arquivo) {
    return NextResponse.json(
      { erro: "Arquivo nao encontrado" },
      { status: 404 }
    );
  }

  const caminhoArquivo = tarefa.nome_arquivo;

  if (!fs.existsSync(caminhoArquivo)) {
    return NextResponse.json(
      { erro: "Arquivo nao encontrado no servidor" },
      { status: 404 }
    );
  }

  const nomeArquivo = path.basename(caminhoArquivo);
  const arquivoBuffer = fs.readFileSync(caminhoArquivo);

  return new NextResponse(arquivoBuffer, {
    headers: {
      "Content-Type": "application/octet-stream",
      "Content-Disposition": `attachment; filename="${encodeURIComponent(nomeArquivo)}"`,
      "Content-Length": String(fs.statSync(caminhoArquivo).size),
    },
  });
}
