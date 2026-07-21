import type { Metadata } from "next";
import "./globals.css";

export const metadata: Metadata = {
  title: "BaixaAqui - Baixe Videos e Musicas de Qualquer Plataforma",
  description:
    "Baixe videos e musicas do YouTube, TikTok, Instagram, Twitter e muito mais. Gratis, rapido e seguro.",
};

export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="pt-BR">
      <body>{children}</body>
    </html>
  );
}
