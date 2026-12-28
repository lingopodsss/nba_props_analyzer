import os
from datetime import date, datetime, timedelta, timezone
from html import escape

import requests
import streamlit as st
from dotenv import load_dotenv
from nba_api.stats.endpoints import playergamelog
from nba_api.stats.static import players, teams

from card_aposta import CSS

load_dotenv()
st.set_page_config(page_title="NBA Props Analyzer", page_icon="🏀", layout="wide")
API_KEY = os.getenv("BALLDONTLIE_API_KEY", "").strip()
BRASILIA = timezone(timedelta(hours=-3))
MERCADOS = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}

today = date.today()
inicio = today.year if today.month >= 10 else today.year - 1
TEMPORADA = f"{inicio}-{str(inicio + 1)[-2:]}"


@st.cache_data(ttl=900, show_spinner=False)
def api_get(endpoint, params=None):
    if not API_KEY:
        raise RuntimeError("Preencha BALLDONTLIE_API_KEY no arquivo .env.")
    r = requests.get(f"https://api.balldontlie.io/v1/{endpoint}",
                     headers={"Authorization": API_KEY}, params=params, timeout=25)
    if r.status_code == 429:
        raise RuntimeError("Limite do plano gratuito atingido. Espere 1 minuto.")
    r.raise_for_status()
    return r.json()["data"]


@st.cache_data(ttl=1800, show_spinner="Buscando jogos do jogador...")
def historico(jogador_id):
    return playergamelog.PlayerGameLog(
        player_id=jogador_id, season=TEMPORADA, timeout=30).get_data_frames()[0]


def horario(jogo):
    texto = jogo.get("status", "")
    if texto.startswith("20"):
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return dt.astimezone(BRASILIA).strftime("%d/%m às %H:%M (Brasília)")
    return texto


def proximo_jogo(sigla):
    time_id = next(t["id"] for t in api_get("teams") if t["abbreviation"] == sigla)
    jogos = api_get("games", {"team_ids[]": time_id, "start_date": today.isoformat(),
                              "end_date": (today + timedelta(days=10)).isoformat()})
    for j in sorted(jogos, key=lambda j: j["date"]):
        if j.get("status") != "Final":
            fora, casa = j["visitor_team"]["abbreviation"], j["home_team"]["abbreviation"]
            return f"{fora} @ {casa} · {horario(j)} · {ARENAS.get(casa, '')}"
    return "Próximo jogo não encontrado"


def chance(acertos):
    """Frequência histórica suavizada, para nunca dar 0% ou 100%."""
    return (int(acertos.sum()) + 1) / (len(acertos) + 2)


def selo(odd, p):
    if not odd:
        return ""
    v = (odd * p - 1) * 100
    return f' <span class="{"pos" if v > 0 else "neg"}">{v:+.0f}%</span>'



ARENAS = dict(x.split("=") for x in (
 "ATL=State Farm Arena, Atlanta|BOS=TD Garden, Boston|BKN=Barclays Center, Nova York|"
 "CHA=Spectrum Center, Charlotte|CHI=United Center, Chicago|CLE=Rocket Arena, Cleveland|"
 "DAL=American Airlines Center, Dallas|DEN=Ball Arena, Denver|DET=Little Caesars Arena, Detroit|"
 "GSW=Chase Center, São Francisco|HOU=Toyota Center, Houston|IND=Gainbridge Fieldhouse, Indianápolis|"
 "LAC=Intuit Dome, Inglewood|LAL=Crypto.com Arena, Los Angeles|MEM=FedExForum, Memphis|"
 "MIA=Kaseya Center, Miami|MIL=Fiserv Forum, Milwaukee|MIN=Target Center, Minneapolis|"
 "NOP=Smoothie King Center, Nova Orleans|NYK=Madison Square Garden, Nova York|"
 "OKC=Paycom Center, Oklahoma City|ORL=Kia Center, Orlando|PHI=Xfinity Mobile Arena, Filadélfia|"
 "PHX=Mortgage Matchup Center, Phoenix|POR=Moda Center, Portland|SAC=Golden 1 Center, Sacramento|"
 "SAS=Frost Bank Center, San Antonio|TOR=Scotiabank Arena, Toronto|UTA=Delta Center, Salt Lake City|"
 "WAS=Capital One Arena, Washington").split("|"))


def escudo(sigla):
    time = teams.find_team_by_abbreviation(sigla)
    return f"https://cdn.nba.com/logos/nba/{time['id']}/primary/L/logo.svg" if time else ""


st.html("""<style>
.stApp{background:radial-gradient(circle at 20% 0,#1c1745,#090a14 55%);color:#f4f4f8}
.capa{padding:28px;border-radius:18px;background:linear-gradient(110deg,#17408b,#3a1c71 60%,#c9082a)}
.capa h1{margin:0;color:#fff;font-size:38px}.capa p{margin:6px 0 0;color:#dfe3ff}
button[data-baseweb="tab"] p{font-size:18px}
.grade{display:grid;grid-template-columns:repeat(auto-fill,minmax(320px,1fr));gap:16px}
.jogo{background:#14162b;border:1px solid #2d3160;border-radius:16px;padding:18px;text-align:center;color:#fff}
.duelo{display:grid;grid-template-columns:1fr auto 1fr;gap:10px;align-items:center}
.duelo img{width:84px;height:84px;object-fit:contain}.duelo b{display:block;font-size:14px}
.hora{color:#38d9c4;font-weight:700;margin-top:12px}.local{color:#aab3e0;font-size:13px}
</style>""")


def cartao(j):
    lados = []
    for t in (j["visitor_team"], j["home_team"]):
        lados.append(f'<div><img src="{escudo(t["abbreviation"])}" alt="">'
                     f'<b>{escape(t["full_name"])}</b></div>')
    meio = "@"
    if j.get("home_team_score"):
        meio = f'{j["visitor_team_score"]} x {j["home_team_score"]}'
    local = ARENAS.get(j["home_team"]["abbreviation"], "")
    return (f'<div class="jogo"><div class="duelo">{lados[0]}<h3>{meio}</h3>{lados[1]}</div>'
            f'<div class="hora">{escape(horario(j))}</div>'
            f'<div class="local">📍 {local}</div></div>')


st.html('<div class="capa"><h1>🏀 NBA Props Analyzer</h1>'
        '<p>Estatísticas, linhas e jogos do dia</p></div>')
tab_analise, tab_jogos = st.tabs(["📊 Analisar jogador", "📅 Jogos do dia"])

with tab_analise:
    lista = sorted(players.get_active_players(), key=lambda p: p["full_name"])
    jogador = st.selectbox("Jogador (digite para buscar)", lista, index=None,
                           format_func=lambda p: p["full_name"])
    jogos = None
    if jogador:
        try:
            jogos = historico(jogador["id"])
        except Exception as erro:
            st.error(f"O site da NBA não respondeu. Tente de novo. ({erro})")

    if jogos is not None and jogos.empty:
        st.info("Este jogador ainda não tem jogos nesta temporada.")
    elif jogos is not None:
        sigla = jogos.iloc[0]["MATCHUP"][:3]
        time = teams.find_team_by_abbreviation(sigla)["full_name"]
        try:
            proximo = proximo_jogo(sigla)
        except Exception as erro:
            proximo = "Próximo jogo indisponível"
            st.warning(str(erro))

        st.caption("As linhas vêm da média dos últimos 10 jogos. Ajuste para as da casa de apostas. "
                   "As odds são opcionais.")
        linhas, odds = {}, {}
        for col, (mercado, sig) in zip(st.columns(3), MERCADOS.items()):
            sugestao = max(0.5, int(jogos[sig].head(10).mean()) - 0.5)
            linhas[sig] = col.number_input(f"{mercado}: linha", 0.5, 80.5, sugestao, 1.0,
                                           key=f"l{sig}{jogador['id']}")
            odds[sig] = col.number_input(f"{mercado}: odd", 1.01, 1000.0, None,
                                         key=f"o{sig}{jogador['id']}")
        odd_multi = st.number_input("Odd da múltipla (as três juntas)", 1.01, 10000.0, None,
                                    key=f"m{jogador['id']}")

        pernas, juntas = "", None
        for mercado, sig in MERCADOS.items():
            acertos = jogos[sig] > linhas[sig]
            juntas = acertos if juntas is None else juntas & acertos
            p = chance(acertos)
            dez = acertos.head(10)
            pernas += (f'<div class="perna"><span>{mercado} mais de {linhas[sig]}</span>'
                       f'<span>{int(dez.sum())} de {len(dez)} · justa est. {1 / p:.2f}'
                       f'{selo(odds[sig], p)}</span></div>')
        p = chance(juntas)
        numeros = " / ".join(str(int(v) + 1) for v in linhas.values())
        foto = f"https://cdn.nba.com/headshots/nba/latest/1040x760/{jogador['id']}.png"
        multi = f"{odd_multi:.2f}" if odd_multi else "—"
        valor = selo(odd_multi, p) or "—"

        st.html(f"""<style>{CSS}
.foto{{width:160px;height:160px;border-radius:50%;object-fit:cover;border:4px solid #38d9c4}}</style>
<div class="card">
 <div class="topo"><span><img src="{escudo(sigla)}" width="34" alt=""> {escape(time)}</span><span>{escape(proximo)}</span></div>
 <div class="meio"><img class="foto" src="{foto}" alt="">
  <div class="info"><div class="nome">{escape(jogador['full_name'])}</div>
  <div class="linha-num">{numeros}</div>{pernas}</div></div>
 <div class="rodape">
  <div>Odd da múltipla<b>{multi}</b></div>
  <div>Justa estimada<b>{1 / p:.2f}</b></div>
  <div>Valor estimado<b>{valor}</b></div>
 </div>
 <p class="topo">Estimativa baseada só em {len(jogos)} jogos desta temporada.
 Não considera adversário nem desfalques.</p>
</div>""")

        st.subheader("Últimos 10 jogos")
        tabela = jogos.head(10)[["GAME_DATE", "MATCHUP", "MIN", "PTS", "REB", "AST"]]
        tabela.columns = ["Data", "Jogo", "Minutos", *MERCADOS]
        st.dataframe(tabela, hide_index=True)

with tab_jogos:
    dia = st.date_input("Data", value=today, format="DD/MM/YYYY")
    try:
        partidas = api_get("games", {"dates[]": dia.isoformat(), "per_page": 100})
        if not partidas:
            st.info("Nenhum jogo nesta data.")
        if partidas:
            st.html(f'<div class="grade">{"".join(cartao(j) for j in partidas)}</div>')
            st.caption("O local é a arena do mandante. Jogos em campo neutro podem ser diferentes.")
    except Exception as erro:
        st.error(f"Não foi possível carregar os jogos: {erro}")
