"""Gera as artes dos stories de santos a partir de sanctus/santos.csv. Só gera imagem: não publica nada.

Uso:    python3 sanctus/gerar_santos.py 2026-12-14 [2026-12-15 ...]
Saída:  sanctus/midia/AAAA-MM-DD-santos.jpg    "Hoje também é dia de"
        sanctus/midia/AAAA-MM-DD-historia.jpg  só se existir sanctus/historias/AAAA-MM-DD.txt
Datas de nascimento e morte só aparecem na arte quando a linha está com conferido=sim.
Precisa do Playwright:  pip install playwright && playwright install chromium
"""
import csv
import html
import re
import sys
import tempfile
from pathlib import Path

PASTA = Path(__file__).resolve().parent
MESES = "janeiro fevereiro março abril maio junho julho agosto setembro outubro novembro dezembro".split()
FECHOS = {"Natal do Senhor": "Glória a Deus nas alturas."}


def fontes():
    css = ""
    for arquivo in sorted((PASTA / "fontes").glob("*.woff2")):
        achado = re.fullmatch(r"(cormorant-garamond|eb-garamond)-(latin|latin-ext)-(\d+)-(\w+)", arquivo.stem)
        familia, subconjunto, peso, estilo = achado.groups()
        nome = "Cormorant Garamond" if familia.startswith("cormorant") else "EB Garamond"
        faixa = "U+0100-024F" if subconjunto == "latin-ext" else "U+0000-00FF,U+2000-206F"
        css += (f"@font-face{{font-family:'{nome}';font-weight:{peso};font-style:{estilo};"
                f"unicode-range:{faixa};src:url('{arquivo.as_uri()}')}}")
    return css


def pagina(miolo):
    return f'''<!doctype html><meta charset="utf-8"><style>{fontes()}
body{{margin:0;width:1080px;height:1920px;position:relative;overflow:hidden;background:#f6efdf;color:#2a2118;font-family:'EB Garamond',serif}}
.c{{position:absolute;left:130px;right:130px;top:240px;bottom:140px;display:flex;flex-direction:column;align-items:center;text-align:center}}
.t{{font-family:'Cormorant Garamond',serif;font-weight:700;color:#16233f;line-height:1.08}}
.v{{font-style:italic;color:#8e1f1b}}</style>
<svg width="1080" height="1920" style="position:absolute;left:0;top:0" fill="none" stroke="#c9a24b">
<rect x="36" y="36" width="1008" height="1848" stroke-width="3"/>
<path d="M64 1856V500C64 280 300 140 540 96C780 140 1016 280 1016 500V1856Z" stroke-width="2"/>
<path d="M36 96L96 36M984 36L1044 96M36 1824L96 1884M984 1884L1044 1824" stroke-width="2"/></svg>
<div class="c">{miolo}</div>'''


def anos(s):
    if s["conferido"] != "sim":
        return ""
    if s["nascimento"] and s["morte"]:
        return f'{s["nascimento"]} – {s["morte"]}'
    return f'† {s["morte"]}' if s["morte"] else ""


def rodape(frase):
    return (f'<div style="flex-grow:1"></div><div class="v" style="font-size:42px">{html.escape(frase)}</div>'
            '<div style="margin-top:30px;font-size:30px">@sanctusmusicoficial</div>')


def arte_tambem(dia_texto, outros):
    linhas = ""
    for s in outros[:5]:
        quando = anos(s)
        linhas += (f'<div style="border-bottom:2px solid #c9a24b;padding:34px 0 30px">'
                   f'<div class="t" style="font-size:56px">{html.escape(s["santo"])}</div>'
                   f'<div style="margin-top:6px;font-size:34px;font-style:italic">{html.escape(s["titulo"])}</div>'
                   + (f'<div style="margin-top:8px;font-size:36px;color:#8e1f1b">{quando}</div>' if quando else "")
                   + "</div>")
    return pagina(f'<div class="v" style="font-size:36px">{dia_texto}</div>'
                  '<div class="t" style="margin-top:14px;font-size:76px">Hoje também é dia de</div>'
                  '<div style="width:160px;height:3px;background:#c9a24b;margin-top:30px"></div>'
                  f'<div style="flex-grow:1"></div><div style="width:100%;margin-top:20px">{linhas}</div>'
                  + rodape("Santos e beatos de Deus, rogai por nós."))


def arte_historia(dia_texto, santo, texto):
    cabecalho = santo["titulo"] + (f" · {anos(santo)}" if anos(santo) else "")
    fecho = FECHOS.get(santo["santo"], f'{santo["santo"]}, rogai por nós.')
    return pagina(f'<div class="v" style="font-size:36px">Santo do dia · {dia_texto}</div>'
                  f'<div class="t" style="margin-top:14px;font-size:82px">{html.escape(santo["santo"])}</div>'
                  f'<div style="margin-top:14px;font-size:34px">{html.escape(cabecalho)}</div>'
                  '<div style="width:160px;height:3px;background:#c9a24b;margin-top:34px"></div>'
                  f'<div id="texto" style="flex-grow:1;display:flex;align-items:center;font-size:46px;line-height:1.45">{html.escape(texto)}</div>'
                  f'<div class="v" style="font-size:42px">{html.escape(fecho)}</div>'
                  '<div style="margin-top:30px;font-size:30px">@sanctusmusicoficial</div>')


def main():
    dias = sys.argv[1:]
    if not dias or not all(re.fullmatch(r"\d{4}-\d{2}-\d{2}", d) for d in dias):
        sys.exit("Uso: python3 sanctus/gerar_santos.py AAAA-MM-DD [AAAA-MM-DD ...]")
    from playwright.sync_api import sync_playwright
    with open(PASTA / "santos.csv", encoding="utf-8") as f:
        santos = list(csv.DictReader(f))
    with sync_playwright() as p, tempfile.TemporaryDirectory() as temp:
        navegador = p.chromium.launch()
        tela = navegador.new_page(viewport={"width": 1080, "height": 1920})

        def salvar(conteudo, nome):
            arquivo = Path(temp) / "arte.html"
            arquivo.write_text(conteudo, encoding="utf-8")
            tela.goto(arquivo.as_uri())
            tela.evaluate("document.fonts.ready")
            tela.evaluate("""(() => {const c=document.querySelector('.c'), t=document.getElementById('texto');
                for (let n=45; t && n>=34 && c.scrollHeight>c.clientHeight; n--) t.style.fontSize=n+'px';})()""")
            sobra = tela.evaluate("(() => {const c=document.querySelector('.c'); return c.scrollHeight - c.clientHeight})()")
            if sobra > 0:
                print(f"ATENÇÃO {nome}: o texto não coube ({sobra}px). Encurte antes de publicar.")
            tela.screenshot(path=str(PASTA / "midia" / nome), type="jpeg", quality=93)
            print(f"gerado sanctus/midia/{nome}")

        for dia in dias:
            do_dia = [s for s in santos if s["data"] == dia[5:]]
            if not do_dia:
                print(f"{dia}: não há santos na lista")
                continue
            dia_texto = f"{int(dia[8:])} de {MESES[int(dia[5:7]) - 1]}"
            salvar(arte_tambem(dia_texto, [s for s in do_dia if s["principal"] != "sim"]), f"{dia}-santos.jpg")
            historia = PASTA / "historias" / f"{dia}.txt"
            if historia.is_file():
                bruto = historia.read_text(encoding="utf-8")
                texto = bruto.split("FONTES:")[0].replace("TEXTO:", "").strip()
                principal = next(s for s in do_dia if s["principal"] == "sim")
                salvar(arte_historia(dia_texto, principal, texto), f"{dia}-historia.jpg")
        navegador.close()


if __name__ == "__main__":
    main()
