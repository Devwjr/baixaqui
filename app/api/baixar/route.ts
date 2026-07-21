import { NextResponse } from "next/server";
import { criarTarefa } from "@/lib/tasks";

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const url = body.url;
    const qualidade = body.qualidade || "2";
    const opcaoSalvar = body.opcao_salvar || "1";
    const caminhoPersonalizado = body.caminho_personalizado || "";

    if (!url) {
      return NextResponse.json({ erro: "URL nao fornecida" }, { status: 400 });
    }

    const id = criarTarefa(url, qualidade, opcaoSalvar, caminhoPersonalizado || undefined);
    return NextResponse.json({ id_tarefa: id });
  } catch (erro: unknown) {
    const mensagem = erro instanceof Error ? erro.message : "Erro desconhecido";
    return NextResponse.json({ erro: mensagem }, { status: 400 });
  }
}
