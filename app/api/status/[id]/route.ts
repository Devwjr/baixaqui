import { NextResponse } from "next/server";
import { obterTarefa } from "@/lib/tasks";

export async function GET(
  _request: Request,
  { params }: { params: { id: string } }
) {
  const { id } = params;
  const tarefa = obterTarefa(id);

  if (!tarefa) {
    return NextResponse.json(
      { erro: "Tarefa nao encontrada" },
      { status: 404 }
    );
  }

  return NextResponse.json(tarefa);
}
