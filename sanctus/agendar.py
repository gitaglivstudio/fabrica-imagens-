"""Agenda no Buffer, por período, os posts do dia que estão em calendario.csv (Instagram do Sanctus).

Roda no PC, chamado pelo cron (instalar_cron.sh). Períodos:
  manhã          posts antes das 12h, agendados a partir das 04:47
  tarde e noite  posts das 12h em diante, agendados a partir das 11:47

Chave: BUFFER_API_KEY do ambiente ou do .env da fabrica-musica. Nunca vai para o GitHub.

Teste sem enviar nada:  SIMULAR=true DATA=2026-12-14 python3 sanctus/agendar.py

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
FEITOS = PASTA / "agendados.json"  # o que já foi, para não chamar o Buffer à toa
ENV_FABRICA = Path.home() / "projetos" / "fabrica-musica" / ".env"


def chave_buffer():
    chave = os.getenv("BUFFER_API_KEY", "").strip()
    if not chave and ENV_FABRICA.is_file():
        for linha in ENV_FABRICA.read_text(encoding="utf-8").splitlines():
            nome, _, valor = linha.partition("=")
            if nome.strip() == "BUFFER_API_KEY":
                chave = valor.strip().strip("\"'")
    if not chave:
        sys.exit(f"Não achei BUFFER_API_KEY em {ENV_FABRICA}")
    return chave


def periodo_aberto(hora, dia, agora):
    abre = "04:47" if hora < "12:00" else "11:47"
    return agora >= datetime.strptime(f"{dia} {abre}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO)


def chamar(consulta, variaveis=None):
    pedido = urllib.request.Request(
        "https://api.buffer.com",
        data=json.dumps({"query": consulta, "variables": variaveis or {}}).encode(),
        headers={"Authorization": f"Bearer {chave_buffer()}",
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
    texto_dia = os.getenv("DATA", "").strip() or agora.date().isoformat()
    dia = datetime.strptime(texto_dia, "%Y-%m-%d").date()
    simular = os.getenv("SIMULAR", "").lower() == "true"
    feitos = json.loads(FEITOS.read_text(encoding="utf-8")) if FEITOS.is_file() else []

    with open(PASTA / "calendario.csv", encoding="utf-8", newline="") as arquivo:
        do_dia = [l for l in csv.DictReader(arquivo) if l["data"] == texto_dia]
    if not do_dia:
        print(f"{agora:%d/%m %H:%M} sem posts no calendario.csv para {texto_dia}")
        return

    pendentes = []
    for linha in sorted(do_dia, key=lambda l: l["hora"]):
        chave = f"{linha['data']} {linha['hora']} {linha['tipo']}"
        previsto = datetime.strptime(f"{linha['data']} {linha['hora']}", "%Y-%m-%d %H:%M").replace(tzinfo=FUSO)
        if chave in feitos or agora - previsto > TOLERANCIA:
            continue
        if simular or periodo_aberto(linha["hora"], texto_dia, agora):
            pendentes.append((chave, previsto, linha))
    if not pendentes:
        return  # nada novo neste período

    faltando = [n for _, _, l in pendentes for n in l["imagens"].split("|")
                if not (PASTA / "midia" / n.strip()).is_file()]
    if faltando:
        sys.exit("Imagens que não existem em midia/: " + ", ".join(faltando))

    org, canal = achar_canal()
    ocupados = horarios_ocupados(org, canal, dia)
    falhas = 0
    margem = timedelta(minutes=2)
    for chave, previsto, linha in pendentes:
        quando = previsto if previsto > agora else agora + timedelta(minutes=5)
        if any(previsto - margem <= h <= quando + margem for h in ocupados):
            print(f"JÁ EXISTE: {chave}")
        elif simular:
            print(f"SIMULAÇÃO, agendaria: {chave} -> {linha['imagens']}")
            continue
        else:
            erro = criar(canal, linha, quando)
            if erro:
                falhas += 1
                print(f"FALHOU: {chave}: {erro}")
                continue
            print(f"AGENDADO: {chave}")
        if not simular:
            feitos.append(chave)
            FEITOS.write_text(json.dumps(feitos, indent=1), encoding="utf-8")
    if falhas:
        sys.exit(f"{falhas} post(s) não foram agendados.")


if __name__ == "__main__":
    main()
