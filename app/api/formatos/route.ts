import { NextResponse } from "next/server";
import { obterFormatos } from "@/lib/tasks";

export async function POST(request: Request) {
  try {
    const body = await request.json();
    const url = body.url;

    if (!url) {
      return NextResponse.json({ erro: "URL nao fornecida" }, { status: 400 });
    }

    const dados = await obterFormatos(url);
    return NextResponse.json(dados);
  } catch (erro: unknown) {
    const mensagem = erro instanceof Error ? erro.message : "Erro desconhecido";
    return NextResponse.json({ erro: mensagem }, { status: 400 });
  }
}
