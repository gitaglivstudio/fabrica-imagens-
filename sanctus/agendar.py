"""Agenda no Buffer os posts do dia que estão em calendario.csv (Instagram do Sanctus).

Variáveis de ambiente:
  BUFFER_API_KEY  chave da API do Buffer (fica nos Secrets do GitHub, nunca no código)
  DATA            dia no formato AAAA-MM-DD (vazio = hoje, horário de Brasília)
  SIMULAR         "true" = só mostra o que faria, sem agendar nada

Colunas do calendario.csv:
  data     AAAA-MM-DD
  hora     HH:MM (Brasília)
  tipo     story ou post
  imagens  nome do arquivo em midia/ (carrossel: vários separados por |)
  legenda  texto do post (story pode ficar vazio; use aspas se tiver vírgula)
"""
import csv
import json
import os
import sys
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

PASTA = Path(__file__).resolve().parent
FUSO = ZoneInfo("America/Sao_Paulo")
CANAL = "sanctusmusicoficial"
REPO = os.getenv("GITHUB_REPOSITORY") or "gitaglivstudio/fabrica-imagens-"
BASE_MIDIA = f"https://raw.githubusercontent.com/{REPO}/main/sanctus/midia/"
TOLERANCIA = timedelta(hours=2)  # post atrasado até 2h ainda sai, 5 minutos depois


def chamar(consulta, variaveis=None):
    pedido = urllib.request.Request(
        "https://api.buffer.com",
        data=json.dumps({"query": consulta, "variables": variaveis or {}}).encode(),
        headers={"Authorization": f"Bearer {os.environ['BUFFER_API_KEY'].strip()}",
                 "Content-Type": "application/json",
                 "User-Agent": "sanctus-agendador/1.0"},
    )
    try:
        with urllib.request.urlopen(pedido, timeout=90) as resposta:
            corpo = json.load(resposta)
    except urllib.error.HTTPError as erro:
        sys.exit(f"O Buffer respondeu HTTP {erro.code}: {erro.read().decode(errors='replace')[:500]}")
    if corpo.get("errors"):
        sys.exit("Erro do Buffer: " + "; ".join(e.get("message", "") for e in corpo["errors"]))
    return corpo["data"]


def achar_canal():
    conta = chamar("query { account { organizations { id } } }")
    for org in conta["account"]["organizations"]:
        canais = chamar("query($input: ChannelsInput!) { channels(input: $input) { id name service } }",
                        {"input": {"organizationId": org["id"]}})["channels"]
        for canal in canais:
            if canal["service"] == "instagram" and canal["name"] == CANAL:
                return org["id"], canal["id"]
    sys.exit(f"Canal do Instagram '{CANAL}' não encontrado no Buffer.")


def horarios_ocupados(org, canal, dia):
    inicio = datetime.combine(dia, datetime.min.time(), FUSO)
    dados = chamar(
        "query($input: PostsInput!) { posts(first: 100, input: $input) { edges { node { dueAt } } } }",
        {"input": {"organizationId": org, "filter": {
            "channelIds": [canal],
            "status": ["scheduled", "sending", "sent"],
            "dueAt": {"start": iso(inicio), "end": iso(inicio + timedelta(days=1))},
        }}},
    )
    return [datetime.fromisoformat(e["node"]["dueAt"].replace("Z", "+00:00"))
            for e in dados["posts"]["edges"] if e["node"]["dueAt"]]


def iso(momento):
    return momento.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")


def criar(canal, linha, quando):
    imagens = [n.strip() for n in linha["imagens"].split("|") if n.strip()]
    dados = chamar(
        "mutation($input: CreatePostInput!) { createPost(input: $input) {"
        " ... on PostActionSuccess { post { id } } ... on MutationError { message } } }",
        {"input": {
            "channelId": canal,
            "text": linha["legenda"],
            "schedulingType": "automatic",
            "mode": "customScheduled",
            "dueAt": iso(quando),
            "assets": [{"image": {"url": BASE_MIDIA + n}} for n in imagens],
            "metadata": {"instagram": {"type": linha["tipo"],
                                       "shouldShareToFeed": linha["tipo"] == "post"}},
        }},
    )["createPost"]
    return dados.get("message")


def main():
    agora = datetime.now(FUSO)
    texto_dia = (os.getenv("DATA") or "").strip() or agora.date().isoformat()
    dia = datetime.strptime(texto_dia, "%Y-%m-%d").date()
    simular = os.getenv("SIMULAR", "").lower() == "true"

    with open(PASTA / "calendario.csv", encoding="utf-8", newline="") as arquivo:
        linhas = [l for l in csv.DictReader(arquivo) if l["data"] == texto_dia]
    if not linhas:
        sys.exit(f"Nenhum post no calendario.csv para {texto_dia}. Atualize o calendário.")

    faltando = [n for l in linhas for n in l["imagens"].split("|") if not (PASTA / "midia" / n.strip()).is_file()]
    if faltando:
        sys.exit("Imagens que não existem em midia/: " + ", ".join(faltando))

    org, canal = achar_canal()
    ocupados = horarios_ocupados(org, canal, dia)
    falhas = 0
    for linha in sorted(linhas, key=lambda l: l["hora"]):
        rotulo = f"{linha['data']} {linha['hora']} {linha['tipo']}"
        previsto = datetime.strptime(f"{linha['data']} {linha['hora']}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO)
        quando = previsto
        if previsto <= agora:
            if agora - previsto > TOLERANCIA:
                print(f"PULADO (horário já passou): {rotulo}")
                continue
            quando = agora + timedelta(minutes=5)
        margem = timedelta(minutes=2)
        if any(previsto - margem <= h <= quando + margem for h in ocupados):
            print(f"JÁ EXISTE: {rotulo}")
            continue
        if simular:
            print(f"SIMULAÇÃO, agendaria: {rotulo} -> {linha['imagens']}")
            continue
        erro = criar(canal, linha, quando)
        if erro:
            falhas += 1
            print(f"FALHOU: {rotulo}: {erro}")
        else:
            print(f"AGENDADO: {rotulo}")
    if falhas:
        sys.exit(f"{falhas} post(s) não foram agendados.")


if __name__ == "__main__":
    main()
