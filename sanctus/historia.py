"""Escreve a história de um santo com o Groq (com pesquisa na web). Só escreve: não publica nada.

Uso:    python3 sanctus/historia.py 2026-12-14 "São João da Cruz"
Chave:  GROQ_API_KEY no arquivo sanctus/.env (fica só no PC, o git ignora)
Saída:  sanctus/historias/AAAA-MM-DD.txt
"""
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

PASTA = Path(__file__).resolve().parent
MODELO = "openai/gpt-oss-120b"
PEDIDO = """Pesquise na web e conte a história de {santo}, para um Story do Instagram de um perfil católico.
Regras:
- Português do Brasil, simples e acolhedor.
- De 70 a 90 palavras, com começo, um fato marcante e o que aprendemos hoje.
- Só fatos confirmados nas fontes (prefira Vatican News, CNBB e Canção Nova). Se houver dúvida, deixe de fora.
- Escreva com as suas palavras, sem copiar frases das fontes, sem emojis e sem hashtags.
Responda assim:
TEXTO:
(a história)
FONTES:
(um endereço por linha)"""


def chave():
    valor = os.getenv("GROQ_API_KEY", "").strip()
    arquivo = PASTA / ".env"
    if not valor and arquivo.is_file():
        for linha in arquivo.read_text(encoding="utf-8-sig").splitlines():
            nome, _, resto = linha.partition("=")
            if nome.strip() == "GROQ_API_KEY":
                valor = resto.strip().strip("\"'")
    if not valor:
        sys.exit(f"Falta a chave: coloque GROQ_API_KEY=sua_chave em {arquivo}")
    return valor


def perguntar(santo):
    corpo = {"model": MODELO, "messages": [{"role": "user", "content": PEDIDO.format(santo=santo)}],
             "tools": [{"type": "browser_search"}], "tool_choice": "required",
             "reasoning_effort": "low", "max_completion_tokens": 2000}
    pedido = urllib.request.Request(
        "https://api.groq.com/openai/v1/chat/completions", data=json.dumps(corpo).encode(),
        headers={"Authorization": f"Bearer {chave()}", "Content-Type": "application/json",
                 "User-Agent": "sanctus-historia/1.0"})
    try:
        with urllib.request.urlopen(pedido, timeout=180) as resposta:
            dados = json.load(resposta)
    except urllib.error.HTTPError as erro:
        sys.exit(f"O Groq respondeu HTTP {erro.code}: {erro.read().decode(errors='replace')[:500]}")
    except urllib.error.URLError as erro:
        sys.exit(f"Sem conexão com o Groq: {erro.reason}")
    texto = dados["choices"][0]["message"].get("content") or ""
    texto = re.sub(r"【[^】]*】", "", texto).strip()  # tira as marcas de citação da pesquisa
    if not texto:
        sys.exit("O Groq não devolveu texto. Tente de novo.")
    return texto


def main():
    if len(sys.argv) != 3 or not re.fullmatch(r"\d{4}-\d{2}-\d{2}", sys.argv[1]):
        sys.exit('Uso: python3 sanctus/historia.py AAAA-MM-DD "Nome do santo"')
    dia, santo = sys.argv[1], sys.argv[2]
    texto = perguntar(santo)
    destino = PASTA / "historias" / f"{dia}.txt"
    destino.parent.mkdir(exist_ok=True)
    destino.write_text(texto + "\n", encoding="utf-8")
    print(texto)
    print(f"\nSalvo em {destino}. Nada foi publicado.")


if __name__ == "__main__":
    main()
