"""Card de análise de SGP (múltipla do mesmo jogo).
Teste: streamlit run card_aposta.py
No seu app: from card_aposta import mostrar_card
"""
from html import escape
from math import prod

import streamlit as st

CSS = """
.card{max-width:720px;margin:auto;padding:24px;border-radius:14px;color:#fff;
 background:linear-gradient(150deg,#101a3a,#1d1140);border:1px solid #3b3f7a;
 font-family:system-ui,sans-serif}
.topo{display:flex;justify-content:space-between;color:#aab3e0;font-size:14px}
.meio{display:flex;gap:24px;flex-wrap:wrap;margin:18px 0}
.avatar{width:140px;height:140px;border-radius:50%;border:4px solid #38d9c4;
 display:flex;align-items:center;justify-content:center;font-size:44px;font-weight:800}
.info{flex:1;min-width:260px}
.nome{font-size:32px;font-weight:800}
.linha-num{font-size:44px;font-weight:900;color:#38d9c4}
.perna{display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap;
 background:#ffffff12;padding:10px 12px;border-radius:8px;margin-top:8px}
.pos{color:#4ade80}.neg{color:#ff7b8a}
.rodape{display:flex;gap:32px;flex-wrap:wrap;align-items:center;
 border-top:1px solid #3b3f7a;padding-top:14px}
.rodape b{display:block;font-size:26px}
"""


def valor(odd, justa):
    """Valor esperado em %: positivo = odd paga mais que o justo."""
    return (odd / justa - 1) * 100


def selo(v):
    return f'<span class="{"pos" if v > 0 else "neg"}">{v:+.1f}%</span>'


def mostrar_card(jogador, time, jogo, pernas, odd_sgp, justa_sgp, desfalques=()):
    """pernas: lista de dicts {mercado, linha, odd, justa}. Odds decimais."""
    iniciais = "".join(p[0] for p in jogador.split()[:2]).upper()
    numeros = " / ".join(str(int(p["linha"]) + 1) for p in pernas)
    linhas = "".join(
        f'<div class="perna"><span>{escape(p["mercado"])} mais de {p["linha"]}</span>'
        f'<span>odd {p["odd"]:.2f} · justa {p["justa"]:.2f} '
        f'{selo(valor(p["odd"], p["justa"]))}</span></div>'
        for p in pernas
    )
    produto = prod(p["odd"] for p in pernas)
    ev = valor(odd_sgp, justa_sgp)
    veredito = "Tem valor" if ev > 0 else "Sem valor"
    fora = (f'<p class="topo">Fora: {escape(", ".join(desfalques))}</p>'
            if desfalques else "")
    st.html(f"""<style>{CSS}</style>
<div class="card">
 <div class="topo"><span>{escape(time)}</span><span>{escape(jogo)}</span></div>
 <div class="meio">
  <div class="avatar">{escape(iniciais)}</div>
  <div class="info"><div class="nome">{escape(jogador)}</div>
   <div class="linha-num">{numeros}</div>{linhas}</div>
 </div>
 <div class="rodape">
  <div>Odd da múltipla<b>{odd_sgp:.2f}</b></div>
  <div>Odd justa<b>{justa_sgp:.2f}</b></div>
  <div>Valor esperado<b>{selo(ev)}</b></div>
  <div>{veredito}<br><small>{valor(odd_sgp, produto):+.1f}% vs. produto das pernas</small></div>
 </div>{fora}
</div>""")


if __name__ == "__main__":
    # Dados copiados da sua foto
    mostrar_card(
        "Ja Morant", "Portland Trail Blazers", "POR @ WAS",
        [
            {"mercado": "Pontos", "linha": 25.5, "odd": 3.23, "justa": 4.56},
            {"mercado": "Rebotes", "linha": 3.5, "odd": 1.93, "justa": 2.42},
            {"mercado": "Assistências", "linha": 7.5, "odd": 2.76, "justa": 3.23},
        ],
        odd_sgp=20.00, justa_sgp=21.51,
        desfalques=["Damian Lillard", "Vit Krejci", "Shaedon Sharpe", "John Tonje"],
    )
