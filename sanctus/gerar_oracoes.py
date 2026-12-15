"""Gera os stories de oração (manhã e noite) a partir de sanctus/oracoes.csv. Só gera imagem: não publica nada.

Uso:    python3 sanctus/gerar_oracoes.py 2026-12-21 2027-02-01
Saída:  sanctus/stories/stories_oracao_dia/AAAA-MM-DD_stories_dia.jpg e _stories_noite.jpg

O dia da semana é calculado pela data. Linha com "quando" MM-DD (data especial)
passa na frente da linha do dia da semana (seg, ter, ... dom).
Precisa do Playwright:  pip install playwright && playwright install chromium
"""
import csv
import html
import sys
import tempfile
from datetime import date, timedelta
from pathlib import Path

from gerar_santos import pagina

PASTA = Path(__file__).resolve().parent
SAIDA = PASTA / "stories" / "stories_oracao_dia"
CHAVES = "seg ter qua qui sex sab dom".split()
NOMES = "Segunda Terça Quarta Quinta Sexta Sábado Domingo".split()
LUA = ('<svg width="90" height="90" viewBox="0 0 90 90" style="margin-top:14px">'
       '<path fill="#e6c87e" d="M52 6A39 39 0 1 0 80 70A33 33 0 0 1 52 6Z"/></svg>')


# ---------- datas especiais: cores e desenhos próprios ----------
OURO = "#e9c978"


def estrela(x, y, r, cor=OURO, pontas=4):
    import math
    pts = []
    for i in range(pontas * 2):
        raio = r if i % 2 == 0 else r * 0.22
        a = math.pi * i / pontas - math.pi / 2
        pts.append(f"{x + raio * math.cos(a):.1f},{y + raio * math.sin(a):.1f}")
    return f'<polygon points="{" ".join(pts)}" fill="{cor}"/>'


def fogos(x, y, r, cor):
    import math
    riscos = ""
    for i in range(16):
        a = math.pi * i / 8
        c, s = math.cos(a), math.sin(a)
        ini, fim = r * 0.3, r if i % 2 == 0 else r * 0.7
        riscos += (f'<path d="M{x + ini * c:.1f} {y + ini * s:.1f}L{x + fim * c:.1f} {y + fim * s:.1f}"/>'
                   f'<circle cx="{x + (fim + 12) * c:.1f}" cy="{y + (fim + 12) * s:.1f}" r="4" fill="{cor}" stroke="none"/>')
    return f'<g stroke="{cor}" stroke-width="4" stroke-linecap="round">{riscos}</g>'


def svg(largura, altura, miolo):
    return f'<svg width="{largura}" height="{altura}" viewBox="0 0 {largura} {altura}">{miolo}</svg>'


def estrela_de_belem():
    return svg(300, 180, estrela(150, 90, 88) + estrela(150, 90, 34, "#fff4d6")
               + estrela(48, 50, 16) + estrela(258, 62, 12) + estrela(232, 140, 9) + estrela(62, 136, 9))


def presepio(cor=OURO):
    return svg(560, 290, f'''<g fill="none" stroke="{cor}" stroke-width="5" stroke-linecap="round" stroke-linejoin="round">
<path d="M40 110L280 14L520 110M80 96V272M480 96V272M20 272H540"/>
<path d="M232 222H328L312 250H248ZM256 250L238 272M304 250L322 272"/>
<path d="M240 222Q280 180 320 222"/><circle cx="280" cy="188" r="13"/>
<path d="M122 272Q128 180 174 164Q214 182 222 272"/><circle cx="182" cy="140" r="24"/>
<path d="M438 272Q432 176 386 158Q346 180 338 272M448 130V272"/><circle cx="378" cy="134" r="24"/></g>
{estrela(280, 92, 34, cor)}<circle cx="280" cy="188" r="30" fill="none" stroke="{cor}" stroke-width="2"/>''')


def ramos():
    folha = "M0 0C16 -30 58 -36 86 -14C62 14 22 20 0 0Z"
    folhas = ""
    for lado in (1, -1):
        for x, y, giro in ((40, 0, -8), (104, -4, -30), (104, 6, 30), (178, -2, -22), (178, 8, 26), (250, 4, 2)):
            folhas += f'<g transform="translate({360 + lado * x} {110 + y}) scale({lado} 1) rotate({giro})"><path d="{folha}"/></g>'
    bolas = "".join(f'<circle cx="{x}" cy="{y}" r="21" fill="#c23b36"/>' for x, y in ((338, 118), (382, 118), (360, 86)))
    return svg(720, 220, f'<g fill="#5f9372">{folhas}</g>{bolas}' + estrela(360, 30, 26))


def festa():
    return svg(820, 250, fogos(150, 120, 90, OURO) + fogos(420, 100, 62, "#f6efdf")
               + fogos(660, 122, 96, "#e8936b"))


def sol():
    import math
    raios = ""
    for i in range(13):
        a = math.pi * (1 + i / 12)
        fim = 250 if i % 2 == 0 else 195
        raios += f'<path d="M{410 + 130 * math.cos(a):.1f} {270 + 130 * math.sin(a):.1f}L{410 + fim * math.cos(a):.1f} {270 + fim * math.sin(a):.1f}"/>'
    return svg(820, 290, f'<g stroke="#b9862c" stroke-width="6" stroke-linecap="round">{raios}<path d="M110 270H710"/></g>'
               '<path d="M305 270A105 105 0 0 1 515 270Z" fill="#e0ad45"/>')


# (data, período): fundo, cor do título, cor do texto, cor de destaque, desenho do topo, desenho de baixo
TEMAS = {
    ("12-24", "dia"): ("#173c2e", "#f6efdf", "#f6efdf", OURO, estrela_de_belem, ramos),
    ("12-24", "noite"): ("#0e1a3a", "#f6efdf", "#f6efdf", OURO, estrela_de_belem, presepio),
    ("12-25", "dia"): ("#6d171c", "#fff4d6", "#fbf1df", OURO, estrela_de_belem, presepio),
    ("12-25", "noite"): ("#123326", "#f6efdf", "#f6efdf", OURO, estrela_de_belem, ramos),
    ("12-31", "dia"): ("#2b1d45", "#f6efdf", "#f6efdf", OURO, None, festa),
    ("12-31", "noite"): ("#070c1f", "#f6efdf", "#f6efdf", OURO, festa, festa),
    ("01-01", "dia"): ("#fbf3de", "#16233f", "#2a2118", "#8a5f10", None, sol),
    ("01-01", "noite"): ("#14244a", "#f6efdf", "#f6efdf", OURO, None, festa),
}


def arte_especial(dia, periodo, o):
    fundo, titulo, texto, destaque, topo, base = TEMAS[(f"{dia:%m-%d}", periodo)]
    linha = f'{o["selo"]} · {NOMES[dia.weekday()]}, {dia:%d/%m}'
    if periodo == "noite":
        linha = f"Oração da noite · {linha}"
    if topo:
        cabeca = topo()
    else:  # ano: o número é o desenho do topo
        ano = dia.year + 1 if dia.month == 12 else dia.year
        cabeca = f'<div class="t" style="font-size:150px;line-height:1.1;color:{destaque}">{ano}</div>'
    miolo = (f'{cabeca}<div class="v" style="margin-top:20px;font-size:36px">{html.escape(linha)}</div>'
             f'<div class="t" style="margin-top:12px;font-size:78px">{html.escape(o["titulo"])}</div>'
             f'<div style="width:160px;height:3px;background:{destaque};margin-top:30px"></div>'
             '<div style="flex-grow:1;display:flex;align-items:center;font-size:52px;line-height:1.42;'
             f'text-wrap:balance">{html.escape(o["texto"])}</div>{base()}'
             f'<div class="v" style="margin-top:36px;font-size:36px">{html.escape(o["fecho"])}</div>'
             '<div style="margin-top:36px;margin-bottom:40px;font-size:30px">@sanctusmusicoficial</div>')
    estrelinhas = "".join(estrela(x, y, r) for x, y, r in
                          ((190, 330, 12), (880, 290, 16), (120, 620, 9), (955, 690, 11), (110, 1180, 11),
                           (965, 1260, 9), (260, 210, 8), (815, 190, 8))) if dia.strftime("%m-%d") != "01-01" else ""
    return (pagina(miolo) + f"<style>body{{background:{fundo};color:{texto}}}.t{{color:{titulo}}}.v{{color:{destaque}}}</style>"
            f'<svg width="1080" height="1920" style="position:absolute;left:0;top:0;opacity:.75">{estrelinhas}</svg>')


def arte(dia, periodo, o):
    if (f"{dia:%m-%d}", periodo) in TEMAS:
        return arte_especial(dia, periodo, o)
    semana = dia.weekday()
    escuro = periodo == "noite" or semana == 6
    quando = f"{dia:%d/%m}"
    if o["selo"]:
        linha = f'{o["selo"]} · {NOMES[semana]}, {quando}'
    else:
        linha = f"{NOMES[semana]}{'-feira' if semana < 5 else ''}, {quando}" if periodo == "dia" \
            else f"{NOMES[semana]}, {quando}"
    if periodo == "noite":
        linha = f"Oração da noite · {linha}"
    cruz = f'<div style="font-size:100px;line-height:1;color:{"#e6c87e" if escuro else "#8e1f1b"}">†</div>'
    miolo = (f'{LUA if periodo == "noite" else cruz}'
             f'<div class="v" style="margin-top:30px;font-size:36px">{html.escape(linha)}</div>'
             f'<div class="t" style="margin-top:12px;font-size:82px">{html.escape(o["titulo"])}</div>'
             '<div style="width:160px;height:3px;background:#c9a24b;margin-top:32px"></div>'
             '<div style="flex-grow:1;display:flex;align-items:center;font-size:56px;line-height:1.45;'
             f'text-wrap:balance">{html.escape(o["texto"])}</div>'
             f'<div class="v" style="font-size:36px">{html.escape(o["fecho"])}</div>'
             '<div style="margin-top:44px;margin-bottom:100px;font-size:30px">@sanctusmusicoficial</div>')
    estilo = ("<style>body{background:#16233f;color:#f6efdf}.t{color:#f6efdf}.v{color:#e6c87e}</style>"
              if escuro else "")
    return pagina(miolo) + estilo


def main():
    if len(sys.argv) != 3:
        sys.exit("Uso: python3 sanctus/gerar_oracoes.py AAAA-MM-DD AAAA-MM-DD")
    inicio, fim = (date.fromisoformat(a) for a in sys.argv[1:])
    with open(PASTA / "oracoes.csv", encoding="utf-8", newline="") as arquivo:
        textos = {(l["quando"], l["periodo"]): l for l in csv.DictReader(arquivo)}
    from playwright.sync_api import sync_playwright
    SAIDA.mkdir(parents=True, exist_ok=True)
    total = 0
    with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
        navegador = p.chromium.launch()
        tela = navegador.new_page(viewport={"width": 1080, "height": 1920})
        pagina_temp = Path(temp) / "arte.html"
        dia = inicio
        while dia <= fim:
            for periodo in ("dia", "noite"):
                o = textos.get((f"{dia:%m-%d}", periodo)) or textos[(CHAVES[dia.weekday()], periodo)]
                pagina_temp.write_text(arte(dia, periodo, o), encoding="utf-8")
                tela.goto(pagina_temp.as_uri())
                tela.evaluate("document.fonts.ready")
                nome = f"{dia}_stories_{periodo}.jpg"
                if tela.evaluate("(() => {const c=document.querySelector('.c'); return c.scrollHeight - c.clientHeight})()") > 0:
                    sys.exit(f"{nome}: o texto não coube na arte. Encurte e gere de novo.")
                tela.screenshot(path=str(SAIDA / nome), type="jpeg", quality=93)
                total += 1
            dia += timedelta(days=1)
        navegador.close()
    print(f"{total} artes geradas em {SAIDA}. Nada foi publicado.")


if __name__ == "__main__":
    main()
