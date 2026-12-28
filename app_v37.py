import base64
import json
import math
import os
import re
import time as relogio
import unicodedata
from io import BytesIO
from datetime import date, datetime, timedelta, timezone
from html import escape

import numpy as np
import pandas as pd
import requests
import streamlit as st
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont, ImageOps
from dotenv import load_dotenv
from nba_api.stats.endpoints import leaguegamelog, playergamelog
from nba_api.live.nba.endpoints import boxscore, scoreboard
from nba_api.stats.library.http import STATS_HEADERS
from nba_api.stats.static import players, teams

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

load_dotenv()
st.set_page_config(page_title="Análises do Vitin", page_icon=None, layout="wide")
API_KEY = os.getenv("BALLDONTLIE_API_KEY", "").strip()
BRASILIA = timezone(timedelta(hours=-3))
MERCADOS = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}

def hoje_nba():
    return (datetime.now(timezone(timedelta(hours=-3))) - timedelta(hours=5)).date()


today = hoje_nba()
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


def traduzir(texto):
    """Horário do leste dos EUA vira Brasília; jogo em andamento vira AO VIVO."""
    texto = (texto or "").strip()
    m = re.match(r"(\d{1,2}):(\d{2}) ?([ap])\.?m\.? ET", texto, re.I)
    if m:
        hora = int(m[1]) % 12 + (12 if m[3].lower() == "p" else 0)
        agora = date.today()
        # EUA em horário de verão (mar. a nov.): 1 h de diferença; fora dele, 2 h
        verao = date(agora.year, 3, 8) <= agora < date(agora.year, 11, 1)
        return f"{(hora + (1 if verao else 2)) % 24:02d}:{m[2]} (Brasília)"
    if not texto:
        return ""
    if texto.lower().startswith("final"):
        return "Encerrado"
    if re.search(r"qtr|^q\d|half|ot", texto, re.I):
        t = re.sub(r"(\d)(st|nd|rd|th) Qtr", r"\1º quarto", texto)
        t = re.sub(r"^Q(\d)", r"\1º quarto", t)
        t = re.sub("halftime", "Intervalo", t, flags=re.I).replace("OT", "Prorrogação")
        return "AO VIVO · " + t
    return texto


def horario(jogo):
    texto = jogo.get("status", "")
    if texto.startswith("20"):
        dt = datetime.fromisoformat(texto.replace("Z", "+00:00"))
        return dt.astimezone(BRASILIA).strftime("%d/%m às %H:%M (Brasília)")
    return traduzir(texto)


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
            f'<div class="local">{local}</div></div>')


st.html('<div class="capa"><h1>Análises do Vitin</h1>'
        '<p>Estatísticas, linhas e jogos do dia</p></div>')
st.html("""<style>
.block-container{max-width:1800px;padding-left:3vw;padding-right:3vw}
.stApp,.card,.jogo{-webkit-font-smoothing:antialiased;text-rendering:geometricPrecision}
.card{max-width:1200px!important;box-shadow:0 20px 60px #0008}
.capa h1{font-size:clamp(34px,5vw,68px)!important}
.perna{font-size:clamp(14px,1.1vw,18px)}
div[data-testid="stMetric"]{background:linear-gradient(160deg,#1d2048,#12142c);border-radius:18px}
div[data-testid="stMetricValue"]{font-size:clamp(24px,2.6vw,42px)}
@media(max-width:700px){.grade{grid-template-columns:1fr}.capa{padding:18px}}
</style>""")


@st.cache_data(ttl=20, show_spinner=False)
def placar_vivo():
    return scoreboard.ScoreBoard().get_dict()["scoreboard"]


def jogos_de_hoje():
    placar = placar_vivo()
    return placar["games"] if placar.get("gameDate") == today.isoformat() else []


@st.cache_data(ttl=20, show_spinner=False)
def caixa(gid):
    return boxscore.BoxScore(gid).get_dict()["game"]


st.html("""<style>
[data-stale="true"]{opacity:1!important;transition:none!important}
.card,.jogo,.perna{transition:transform .25s,box-shadow .25s,border-color .25s}
.perna:hover{transform:translateY(-2px);box-shadow:0 10px 24px #0007}
.faixa{display:flex;gap:18px;justify-content:center;flex-wrap:wrap;margin:8px 0}
.faixa img{width:58px;height:58px;filter:drop-shadow(0 4px 8px #0008)}
.mini{width:38px;height:38px;border-radius:50%;object-fit:cover;background:#ffffff14;vertical-align:middle}
</style>""")


def tema():
    QUADRA = ("data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' width='1600' height='900' fill='none' "
              "stroke='white' stroke-opacity='.05' stroke-width='3'><circle cx='800' cy='450' r='150'/>"
              "<path d='M800 0V900'/><path d='M0 90H140C420 190 420 710 140 810H0'/>"
              "<path d='M1600 90H1460C1180 190 1180 710 1460 810H1600'/>"
              "<rect x='0' y='330' width='260' height='240'/><rect x='1340' y='330' width='260' height='240'/></svg>")

    st.html("""<style>
    @import url('https://fonts.googleapis.com/css2?family=Outfit:wght@400;500;600;700;800&display=swap');
    .stApp{background:url("__QUADRA__") center/cover fixed,
     radial-gradient(900px 600px at 10% -5%,#3b2a8c66,transparent),
     radial-gradient(900px 600px at 95% 10%,#c9452f3d,transparent),
     radial-gradient(1000px 700px at 50% 110%,#0f8f8540,transparent),#0b0c1a!important}
    .stApp,.stApp p,.stApp h1,.stApp h2,.stApp h3,.stApp h4,.stApp button,.stApp input,.card,.jogo,.perna{font-family:'Outfit',sans-serif!important}
    .capa{position:relative;overflow:hidden;text-align:center;border-radius:36px!important;padding:44px 24px!important;
     background:linear-gradient(120deg,#2446a8,#6b35c9 50%,#f0643c)!important;box-shadow:0 24px 60px #6b35c955}
    .capa::before,.capa::after{content:"";position:absolute;border-radius:50%;border:3px solid #ffffff30}
    .capa::before{width:260px;height:260px;left:-60px;top:-70px}.capa::after{width:340px;height:340px;right:-90px;bottom:-190px}
    .capa h1{font-weight:800!important;letter-spacing:-1px}
    button[data-baseweb="tab"]{background:#ffffff0d!important;border-radius:999px!important;padding:8px 22px!important;transition:.25s}
    button[data-baseweb="tab"][aria-selected="true"]{background:linear-gradient(90deg,#ff8a3d,#ff4f8b)!important;box-shadow:0 8px 22px #ff4f8b55}
    button[data-baseweb="tab"][aria-selected="true"] p{color:#fff!important}
    div[data-baseweb="tab-list"]{gap:10px;flex-wrap:wrap}
    div[data-baseweb="tab-highlight"],div[data-baseweb="tab-border"]{display:none}
    div[data-testid="stMetric"],.jogo,.card{background:linear-gradient(155deg,#ffffff14,#ffffff05)!important;
     border:1px solid #ffffff1f!important;border-radius:28px!important;backdrop-filter:blur(14px);box-shadow:0 18px 40px #0006}
    div[data-testid="stMetric"]{padding:18px 22px!important}
    .jogo:hover{transform:translateY(-6px);border-color:#ff8a3d!important}
    .perna{border-radius:18px!important;background:#ffffff0f!important}
    div[data-testid="stExpander"] details,div[data-testid="stForm"],div[data-testid="stVerticalBlockBorderWrapper"]{
     border-radius:22px!important;border-color:#ffffff1f!important;background:#ffffff08}
    div[data-testid="stDataFrame"]{border-radius:18px;overflow:hidden}
    div[data-baseweb="select"]>div,div[data-baseweb="input"],div[data-testid="stNumberInput"] div[data-baseweb="input"]{border-radius:999px!important}
    .stApp div.stButton>button,.stApp div[data-testid="stFormSubmitButton"]>button{border:0!important;border-radius:999px!important;
     padding:8px 26px!important;color:#fff!important;font-weight:700!important;background:linear-gradient(90deg,#14b8a6,#3b82f6)!important;
     box-shadow:0 8px 20px #3b82f655;transition:.25s}
    .stApp div.stButton>button:hover{transform:translateY(-2px);filter:brightness(1.15)}
    .faixa img{background:#ffffff10;border-radius:50%;padding:8px;transition:.25s}
    .faixa img:hover{transform:scale(1.18)}
    ::-webkit-scrollbar{width:10px}::-webkit-scrollbar-thumb{background:#ffffff33;border-radius:9px}
    @media(max-width:700px){.capa{border-radius:24px!important;padding:26px 14px!important}}
    </style>""".replace("__QUADRA__", "data:image/svg+xml;base64," + base64.b64encode(QUADRA.split(",", 1)[1].encode()).decode()))


@st.cache_data(ttl=900, show_spinner="Carregando o time...")
def dados_time(time_id, temporada):
    """Cada fonte é buscada à parte: se uma falhar, o resto aparece."""
    from nba_api.stats.endpoints import (commonteamroster, leaguedashplayerstats,
                                         leaguedashteamstats, leaguestandingsv3)
    fontes = {
        "elenco": lambda: commonteamroster.CommonTeamRoster(team_id=time_id, season=temporada, timeout=30),
        "jogadores": lambda: leaguedashplayerstats.LeagueDashPlayerStats(
            season=temporada, per_mode_detailed="PerGame", team_id_nullable=time_id, timeout=30),
        "times": lambda: leaguedashteamstats.LeagueDashTeamStats(
            season=temporada, per_mode_detailed="PerGame", timeout=30),
        "tabela": lambda: leaguestandingsv3.LeagueStandingsV3(season=temporada, timeout=30),
    }
    saida = {}
    for nome, buscar in fontes.items():
        try:
            saida[nome] = buscar().get_data_frames()[0].to_dict("records")
        except Exception:
            saida[nome] = []
    return saida


def limpar_nome(nome):
    sem = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    return " ".join(p for p in sem.replace(".", "").replace("'", "").split() if p not in ("jr", "sr", "ii", "iii", "iv"))


@st.cache_data(ttl=600, show_spinner=False)
def lesoes():
    """Relatório de lesões público da ESPN (fonte não oficial)."""
    r = requests.get("https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries", timeout=20)
    r.raise_for_status()
    return {limpar_nome(i["athlete"]["displayName"]): i for t in r.json()["injuries"] for i in t["injuries"]}


def pagina_time(sigla):
    st.html('<a href="?" target="_self" style="color:#38d9c4;font-size:18px">&larr; Voltar ao site</a>')
    time = teams.find_team_by_abbreviation(sigla)
    if not time:
        st.error("Time não encontrado.")
        return
    d = dados_time(time["id"], TEMPORADA)
    try:
        feridos = lesoes()
    except Exception:
        feridos = None
        st.warning("Relatório de lesões indisponível agora.")
    tabela = next((x for x in d["tabela"] if x["TeamID"] == time["id"]), None)
    geral = next((x for x in d["times"] if x["TEAM_ID"] == time["id"]), None)

    st.html(f'<div class="card" style="display:flex;gap:24px;align-items:center;flex-wrap:wrap;color:#fff">'
            f'<img src="{escudo(sigla)}" width="150" alt=""><div><h1 style="margin:0;color:#fff">{escape(time["full_name"])}</h1>'
            f'<p style="margin:6px 0">{escape(time["city"])}, {escape(time["state"])} · fundado em {time["year_founded"]} · '
            f'{escape(ARENAS.get(sigla, ""))}</p></div></div>')
    if tabela:
        conf = "Leste" if tabela["Conference"] == "East" else "Oeste"
        itens = (("Campanha", f'{tabela["WINS"]}-{tabela["LOSSES"]}'), ("Aproveitamento", f'{tabela["WinPCT"]:.0%}'),
                 (f"Posição no {conf}", f'{tabela["PlayoffRank"]}º'), ("Em casa", str(tabela["HOME"]).strip()),
                 ("Fora", str(tabela["ROAD"]).strip()), ("Últimos 10", str(tabela["L10"]).strip()))
        for col, (nome, valor) in zip(st.columns(6), itens):
            col.metric(nome, valor)
    if geral:
        st.markdown("### Time na temporada (por jogo, com a posição na liga)")
        itens = (("Pontos", "PTS"), ("Rebotes", "REB"), ("Assistências", "AST"), ("Roubos", "STL"),
                 ("Tocos", "BLK"), ("Erros", "TOV"))
        for col, (nome, k) in zip(st.columns(6), itens):
            col.metric(f'{nome} ({geral[k + "_RANK"]}º)', f"{geral[k]:.1f}")
        itens = (("Arremessos", f'{geral["FG_PCT"]:.1%}'), ("3 pontos", f'{geral["FG3_PCT"]:.1%}'),
                 ("Lances livres", f'{geral["FT_PCT"]:.1%}'), ("Saldo por jogo", f'{geral["PLUS_MINUS"]:+.1f}'))
        for col, (nome, valor) in zip(st.columns(4), itens):
            col.metric(nome, valor)

    st.markdown("### Elenco e lesões")
    medias = {x["PLAYER_ID"]: x for x in d["jogadores"]}
    elenco = d["elenco"] or [dict(PLAYER_ID=x["PLAYER_ID"], PLAYER=x["PLAYER_NAME"], NUM="", POSITION="",
                                  HEIGHT="", WEIGHT="", AGE=x.get("AGE", ""), EXP="") for x in d["jogadores"]]
    if not elenco:
        st.info("O site da NBA não respondeu. Atualize a página em instantes.")
    cartoes = ""
    for p in sorted(elenco, key=lambda p: -medias.get(p["PLAYER_ID"], {}).get("MIN", 0)):
        m = medias.get(p["PLAYER_ID"])
        lesao = (feridos or {}).get(limpar_nome(p["PLAYER"]))
        cor, situacao, detalhe = "#4ade80", "Sem lesão informada", ""
        if feridos is None:
            cor, situacao = "#aab3e0", "Situação desconhecida"
        elif lesao and lesao.get("status") != "Active":
            x = lesao.get("details") or {}
            cor = "#ff7b8a" if lesao.get("status") == "Out" else "#ffc83d"
            situacao = {"Out": "Fora", "Day-To-Day": "Dúvida (dia a dia)"}.get(lesao.get("status"), lesao.get("status", ""))
            tipo = " · ".join(str(v) for v in (x.get("type"), x.get("detail"), x.get("side")) if v and v != "Not Specified")
            volta = x.get("returnDate", "")
            detalhe = (f"<br><b>Lesão:</b> {escape(tipo or 'não informada')}" +
                       (f"<br><b>Volta prevista:</b> {volta[8:10]}/{volta[5:7]}" if volta else "") +
                       f'<br><small>{escape(lesao.get("shortComment", ""))}</small>')
        resumo = (f'<div style="margin-top:8px"><b>{m["PTS"]:.1f}</b> pts · <b>{m["REB"]:.1f}</b> reb · '
                  f'<b>{m["AST"]:.1f}</b> ast<br><small>{m["GP"]} jogos · {m["MIN"]:.0f} min</small></div>'
                  if m else '<div style="margin-top:8px"><small>Sem jogos na temporada</small></div>')
        cartoes += (f'<div class="jogo" style="color:#fff;border-color:{cor}!important">'
                    f'<img src="https://cdn.nba.com/headshots/nba/latest/1040x760/{p["PLAYER_ID"]}.png" alt="" '
                    f'style="width:100%;max-width:220px"><h3 style="margin:4px 0;color:#fff">{escape(p["PLAYER"])}</h3>'
                    f'<small>#{p["NUM"]} · {p["POSITION"]} · {p["HEIGHT"]} pés · {p["AGE"]} anos</small>{resumo}'
                    f'<div style="margin-top:8px;color:{cor}"><b>{escape(situacao)}</b></div>{detalhe}</div>')
    st.html(f'<div class="grade">{cartoes}</div>')
    st.caption("Lesões: relatório público da ESPN, em inglês. Pode atrasar em relação ao anúncio oficial.")

    if d["jogadores"]:
        st.markdown("### Todas as estatísticas da temporada (médias por jogo)")
        nomes = {"PLAYER_NAME": "Jogador", "GP": "Jogos", "MIN": "Min", "PTS": "Pts", "REB": "Reb", "AST": "Ast",
                 "OREB": "Reb of.", "DREB": "Reb def.", "STL": "Roubos", "BLK": "Tocos", "TOV": "Erros", "PF": "Faltas",
                 "FGM": "Arr. certos", "FGA": "Arr. tentados", "FG_PCT": "Arr. %", "FG3M": "3 certos",
                 "FG3A": "3 tentados", "FG3_PCT": "3 %", "FTM": "LL certos", "FTA": "LL tentados", "FT_PCT": "LL %",
                 "PLUS_MINUS": "+/-", "DD2": "Duplo-duplo", "TD3": "Triplo-duplo"}
        linhas = [{rotulo: (round(x[k] * 100, 1) if k.endswith("PCT") else x[k]) for k, rotulo in nomes.items() if k in x}
                  for x in sorted(d["jogadores"], key=lambda x: -x["PTS"])]
        st.dataframe(linhas, hide_index=True)


def painel_topo():
    try:
        with open("historico.json", encoding="utf-8") as f:
            apostas = list(json.load(f).values())
    except (OSError, ValueError):
        apostas = []
    do_mes = [a for a in apostas if a["data"][:7] == today.isoformat()[:7]]
    ganhas = [a for a in do_mes if a["resultado"] == "Green"]
    perdidas = [a for a in do_mes if a["resultado"] == "Red"]
    total = sum(10 * ((a.get("odd_casa") or a["odd"]) - 1) for a in ganhas) - 10 * len(perdidas)
    fechadas = len(ganhas) + len(perdidas)
    try:
        proximos = sorted(j["status"] for j in api_get("games", {"dates[]": today.isoformat(), "per_page": 100})
                          if j.get("status", "").startswith("20"))
        proximo = horario({"status": proximos[0]}).split("às ")[1].split(" (")[0] if proximos else "—"
    except Exception:
        proximo = "—"
    try:
        siglas = [t["abbreviation"] for j in api_get("games", {"dates[]": today.isoformat(), "per_page": 100})
                  for t in (j["visitor_team"], j["home_team"])]
        st.html('<div class="faixa">' + "".join(f'<a href="?time={x}" target="_self" title="Ver o time {x}"><img src="{escudo(x)}" alt="{x}"></a>' for x in siglas) + "</div>")
    except Exception:
        pass
    a, b, c, d = st.columns(4)
    a.metric("Lucro simulado do mês", f"R$ {total:+.2f}")
    b.metric("Acerto no mês", f"{len(ganhas) / fechadas:.0%}" if fechadas else "—")
    c.metric("Apostas em aberto", sum(x["resultado"] == "Pendente" for x in apostas))
    d.metric("Próximo jogo (Brasília)", proximo)


if st.query_params.get("time"):
    tema()
    pagina_time(st.query_params["time"])
    st.stop()

painel_topo()
tab_apostas, tab_hist, tab_vivo, tab_tg, tab_analise, tab_jogos = st.tabs(["Apostas do Dia", "Histórico", "Ao vivo", "Telegram", "Analisar jogador", "Jogos do dia"])

def pode_cancelar(a):
    """Só antes de o jogo começar, para o resultado do histórico ser honesto."""
    if a["tipo"] != "Minha aposta" or a["resultado"] != "Pendente" or a["data"] < today.isoformat():
        return False
    if a["data"] > today.isoformat():
        return True
    try:
        jogos = jogos_de_hoje()
    except Exception:
        return False
    siglas = {x["sigla"] for x in a["pernas"]}
    return not any(j["gameStatus"] > 1 and siglas & {j["homeTeam"]["teamTricode"], j["awayTeam"]["teamTricode"]}
                   for j in jogos)


def botao_cancelar(chave, a, onde):
    nomes = ", ".join(sorted({x["nome"] for x in a["pernas"]}))
    if st.button(f"X  Cancelar aposta de {nomes} ({a['data'][8:]}/{a['data'][5:7]})", key=f"{onde}{chave}"):
        if not pode_cancelar(a):
            st.warning("O jogo já começou, então a aposta não pode mais ser cancelada.")
            return
        with open("historico.json", encoding="utf-8") as f:
            h = json.load(f)
        h.pop(chave, None)
        with open("historico.json", "w", encoding="utf-8") as f:
            json.dump(h, f, ensure_ascii=False)
        st.rerun()


def apostar(jogador, sigla, escolha, odd, p):
    """Grava no histórico, para o próximo jogo do time que ainda não começou."""
    try:
        time_id = next(t["id"] for t in api_get("teams") if t["abbreviation"] == sigla)
        agenda = api_get("games", {"team_ids[]": time_id, "start_date": today.isoformat(),
                                   "end_date": (today + timedelta(days=7)).isoformat()})
        j = min((j for j in agenda if j.get("status", "").startswith("20")), key=lambda j: j["date"])
    except Exception:
        st.warning("Não achei um próximo jogo que ainda não começou.")
        return
    try:
        with open("historico.json", encoding="utf-8") as f:
            h = json.load(f)
    except (OSError, ValueError):
        h = {}
    dia = j["date"][:10]
    jogo = f'{j["visitor_team"]["abbreviation"]} @ {j["home_team"]["abbreviation"]}'
    pernas = [dict(id=jogador["id"], nome=jogador["full_name"], sigla=sigla, mercado=m, linha=float(v),
                   jogo=jogo, hora=horario(j)) for m, v in escolha.items()]
    h[f"{dia}|Minha {datetime.now():%H%M%S%f}"] = dict(
        data=dia, tipo="Minha aposta", p=p, odd=round(odd, 2), mercado=False, pernas=pernas, resultado="Pendente")
    with open("historico.json", "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False)
    st.success(f"Aposta anotada para {dia[8:]}/{dia[5:7]} ({jogo}). Veja no Histórico e no Ao vivo.")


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

        st.markdown("#### Fazer aposta simulada de R$ 10")
        escolha = st.multiselect("O que entra na aposta", list(MERCADOS), default=list(MERCADOS),
                                 key=f"e{jogador['id']}")
        if escolha:
            juntas_e = None
            for mercado in escolha:
                acertos = jogos[MERCADOS[mercado]] > linhas[MERCADOS[mercado]]
                juntas_e = acertos if juntas_e is None else juntas_e & acertos
            p_e = chance(juntas_e)
            digitada = odds[MERCADOS[escolha[0]]] if len(escolha) == 1 else (odd_multi if len(escolha) == 3 else None)
            odd_usada = digitada or st.number_input("Odd desta combinação", 1.01, 10000.0, round(1 / p_e, 2),
                                                    key=f"u{jogador['id']}{''.join(escolha)}")
            st.caption(f"Odd usada: {odd_usada:.2f} · chance estimada: {p_e:.0%}")
            if st.button("Apostar R$ 10", key=f"ap{jogador['id']}"):
                apostar(jogador, sigla, {m: linhas[MERCADOS[m]] for m in escolha}, float(odd_usada), float(p_e))

        st.subheader("Últimos 10 jogos")
        tabela = jogos.head(10)[["GAME_DATE", "MATCHUP", "MIN", "PTS", "REB", "AST"]]
        tabela.columns = ["Data", "Jogo", "Minutos", *MERCADOS]
        st.dataframe(tabela, hide_index=True)

@st.cache_resource(ttl=1800, show_spinner="Analisando todos os jogadores...")
def liga():
    return leaguegamelog.LeagueGameLog(
        season=TEMPORADA, player_or_team_abbreviation="P", timeout=60).get_data_frames()[0]


@st.cache_data(ttl=300, show_spinner=False)
def escalacoes(dia):
    """Escalações diárias do NBA.com (prováveis ou confirmadas)."""
    url = f"https://stats.nba.com/js/data/leaders/00_daily_lineups_{dia}.json"
    try:
        r = requests.get(url, headers=STATS_HEADERS, timeout=20, allow_redirects=False)
        return r.json()["games"] if r.status_code == 200 else []
    except Exception:
        return []


def fora_hoje():
    return {p["personId"] for j in escalacoes(today.strftime("%Y%m%d"))
            for lado in ("awayTeam", "homeTeam") for p in j.get(lado, {}).get("players", [])
            if p.get("rosterStatus") == "Inactive"}


def chave_nome(nome):
    sem = unicodedata.normalize("NFKD", nome).encode("ascii", "ignore").decode().lower()
    partes = sem.replace(".", "").replace("'", "").split()
    return " ".join(p for p in partes if p not in ("jr", "sr", "ii", "iii", "iv"))


@st.cache_data(ttl=900, show_spinner="Buscando odds...")
def odds_do_dia(dia):
    """Uma busca por dia, em até 5 jogos (3 créditos por jogo)."""
    try:
        with open("odds.json", encoding="utf-8") as f:
            salvo = json.load(f)
        if salvo["data"] == dia:
            return salvo["jogadores"]
    except (OSError, ValueError, KeyError):
        pass
    chave = os.getenv("ODDS_API_KEY", "").strip()
    if not chave:
        return {}
    base = "https://api.the-odds-api.com/v4/sports/basketball_nba/events"
    mercados = {"player_points": "PTS", "player_rebounds": "REB", "player_assists": "AST"}
    achados = {}
    try:
        eventos = requests.get(base, params={"apiKey": chave}, timeout=20)
        eventos.raise_for_status()
        agora = datetime.now(timezone.utc)
        do_dia = []
        for ev in eventos.json():
            inicio_ev = datetime.fromisoformat(ev["commence_time"].replace("Z", "+00:00"))
            if inicio_ev > agora and (inicio_ev - timedelta(hours=5)).date().isoformat() == dia:
                do_dia.append(ev)
        for ev in do_dia[:5]:
            r = requests.get(f"{base}/{ev['id']}/odds", timeout=20, params={
                "apiKey": chave, "bookmakers": "draftkings,fanduel",
                "markets": ",".join(mercados), "oddsFormat": "decimal"})
            if r.status_code != 200:
                break
            casas = sorted(r.json().get("bookmakers", []), key=lambda c: c["key"] != "draftkings")
            for casa in casas:
                for m in casa["markets"]:
                    for o in m["outcomes"]:
                        if o["name"] == "Over" and m["key"] in mercados:
                            jogador = achados.setdefault(chave_nome(o["description"]), {})
                            jogador.setdefault(mercados[m["key"]], [o["point"], o["price"], casa["title"]])
    except Exception:
        pass
    if achados:
        with open("odds.json", "w", encoding="utf-8") as f:
            json.dump({"data": dia, "jogadores": achados}, f)
    return achados


def metodo():
    """Usa o ajuste de minutos só se ele venceu o teste no passado."""
    try:
        with open("backtest.json", encoding="utf-8") as f:
            return json.load(f)["metodo"]
    except (OSError, ValueError, KeyError):
        return "simples"


def ajustados(g, col, qual=None):
    """g vem do jogo mais recente para o mais antigo."""
    if (qual or metodo()) != "minutos":
        return g[col]
    fator = (g.MIN.head(5).mean() / g.MIN.clip(lower=1)).clip(0.7, 1.3)
    return g[col] * fator


def backtest(dados, dias=21):
    """Refaz a estimativa como se fosse antes de cada jogo e compara com o que aconteceu."""
    datas = set(sorted(dados.GAME_DATE.unique())[-dias:])
    casos = {"simples": [], "minutos": []}
    trios = {"simples": {}, "minutos": {}}
    for _, g in dados.sort_values("GAME_DATE").groupby("PLAYER_ID"):
        numeros = g[["PTS", "REB", "AST"]].to_numpy(float)
        minutos, quando = g.MIN.to_numpy(float), g.GAME_DATE.to_numpy()
        for i in range(10, len(g)):
            if quando[i] not in datas:
                continue
            antes, mins = numeros[:i][::-1], minutos[:i][::-1]
            if mins[:10].mean() < 24:
                continue
            medias = antes[:10].mean(axis=0)
            fator = np.clip(mins[:5].mean() / np.maximum(mins, 1), 0.7, 1.3)
            for qual in casos:
                base = antes * fator[:, None] if qual == "minutos" else antes
                opcoes = []
                for k in range(3):
                    lista = []
                    for f in (0.65, 0.8, 1.0):
                        linha = max(0.5, int(medias[k] * f) - 0.5)
                        acertos = base[:, k] > linha
                        p = 0.6 * (acertos.sum() + 1) / (i + 2) + 0.4 * (acertos[:10].sum() + 1) / 12
                        casos[qual].append((p, numeros[i, k] > linha))
                        lista.append((acertos, numeros[i, k] > linha))
                    opcoes.append(lista)
                if medias[0] < 10 or medias[1] < 3 or medias[2] < 2:
                    continue
                for a1, r1 in opcoes[0]:
                    for a2, r2 in opcoes[1]:
                        for a3, r3 in opcoes[2]:
                            juntas = a1 & a2 & a3
                            p = 0.6 * (juntas.sum() + 1) / (i + 2) + 0.4 * (juntas[:10].sum() + 1) / 12
                            melhor = trios[qual].get(quando[i])
                            if p <= 0.40 and (melhor is None or p > melhor[0]):
                                trios[qual][quando[i]] = (p, bool(r1 and r2 and r3))
    saida = {}
    for qual, lista in casos.items():
        if not lista:
            return None
        p, r = np.array([c[0] for c in lista]), np.array([c[1] for c in lista], float)
        faixas = [dict(Faixa=f"{a}% a {a + 10}%", Previsto=f"{p[m].mean():.0%}", Aconteceu=f"{r[m].mean():.0%}",
                       Casos=int(m.sum()))
                  for a in range(0, 100, 10) for m in [(p * 100 >= a) & (p * 100 < a + 10)] if m.sum() >= 30]
        t = list(trios[qual].values())
        saida[qual] = dict(erro=float(((p - r) ** 2).mean()), faixas=faixas, dias=len(t),
                           previsto=float(np.mean([x[0] for x in t])) if t else 0,
                           acertou=sum(x[1] for x in t))
    saida["metodo"] = "minutos" if saida["minutos"]["erro"] < saida["simples"]["erro"] - 0.0005 else "simples"
    return saida


@st.cache_data(ttl=1800, show_spinner="Analisando...")
def destaques(partidas, fator):
    dados = liga().sort_values("GAME_DATE", ascending=False)
    lista, fora_ids = [], fora_hoje()
    mercado_odds = odds_do_dia(today.isoformat())
    for j in partidas:
        casa, fora = j["home_team"]["abbreviation"], j["visitor_team"]["abbreviation"]
        for sigla in (fora, casa):
            ultimo_do_time = dados[dados.TEAM_ABBREVIATION == sigla].GAME_DATE.max()
            for pid, g in dados.groupby("PLAYER_ID", sort=False):
                if pid in fora_ids or g.iloc[0].TEAM_ABBREVIATION != sigla:
                    continue
                # só quem jogou a última partida do time e tem bastante minuto
                if (len(g) < 10 or g.iloc[0].GAME_DATE != ultimo_do_time
                        or g.head(10).MIN.mean() < 24):
                    continue
                opcoes = []
                for mercado, col, minimo in (("Pontos", "PTS", 10), ("Rebotes", "REB", 4),
                                             ("Assistências", "AST", 3)):
                    media = g.head(10)[col].mean()
                    if media < minimo:
                        continue
                    real = mercado_odds.get(chave_nome(g.iloc[0].PLAYER_NAME), {}).get(col)
                    if mercado_odds and not real:
                        continue
                    linha = real[0] if real else max(0.5, int(media * fator) - 0.5)
                    p = chance(ajustados(g, col) > linha)
                    if real:
                        recente = chance(g.head(10)[col] > linha)
                        p = 0.5 * min(0.94 / real[1], 0.95) + 0.3 * p + 0.2 * recente
                    odd, casa_odd = (real[1], real[2]) if real else (1 / p, "")
                    dez = int((g.head(10)[col] > linha).sum())
                    opcoes.append((p, dez, mercado, linha, media, col, odd, casa_odd))
                if opcoes:
                    p, dez, mercado, linha, media, col, odd, casa_odd = max(opcoes)
                    lista.append(dict(odd=float(odd), casa_odd=casa_odd, p=p, dez=dez, mercado=mercado, linha=linha, media=media,
                                      nome=g.iloc[0].PLAYER_NAME, id=pid, sigla=sigla,
                                      jogo=f"{fora} @ {casa}", hora=horario(j), arena=ARENAS.get(casa, ""),
                                      ult=g.head(10)[col].tolist()[::-1],
                                      cinco=g.head(5)[col].mean(), minutos=g.head(10).MIN.mean()))
    return sorted(lista, key=lambda x: (x["p"], x["dez"]), reverse=True)


def foto(d):
    return f"https://cdn.nba.com/headshots/nba/latest/1040x760/{d['id']}.png"


def grafico(d):
    topo = max(max(d["ult"]), d["linha"], 1)
    barras = "".join(
        f'<div style="flex:1;text-align:center;font-size:11px">{v}<div style="height:{v / topo * 60:.0f}px;'
        f'border-radius:4px;background:{"#4ade80" if v > d["linha"] else "#ff7b8a"}"></div></div>'
        for v in d["ult"])
    return f'<div style="display:flex;gap:4px;align-items:flex-end;margin:12px 0">{barras}</div>'


def multiplas(lista):
    """Uma perna por jogo, para uma não depender da outra."""
    por_jogo = {}
    for d in lista:
        por_jogo.setdefault(d["jogo"], d)
    pernas = list(por_jogo.values())
    cartoes = ""
    for nome, n in (("Dupla", 2), ("Tripla", 3), ("Múltipla de 5", 5)):
        if len(pernas) < n:
            continue
        p = 1.0
        itens = ""
        for d in pernas[:n]:
            p *= d["p"]
            itens += (f'<div class="duelo" style="margin:10px 0"><img src="{foto(d)}" alt="">'
                      f'<div><b>{escape(d["nome"])}</b>{d["mercado"]} mais de {d["linha"]}'
                      f'<br><span class="local">{d["jogo"]}</span></div>'
                      f'<img src="{escudo(d["sigla"])}" alt=""></div>')
        cartoes += (f'<div class="jogo"><h2>{nome}</h2>{itens}'
                    f'<div class="hora">Odd mínima: {1 / p:.2f}</div>'
                    f'<div>Chance estimada: {p:.0%}</div></div>')
    return cartoes


@st.cache_data(ttl=1800, show_spinner=False)
def principais(partidas):
    """Para cada tamanho: a maior chance respeitando a odd mínima daquele tipo."""
    minimos = {1: 1.90, 2: 2.50, 3: 3.50, 4: 5.00, 5: 7.00}
    por_jogo = {}
    for f in (0.8, 1.0, 1.25):
        for d in destaques(partidas, f):
            opcoes = por_jogo.setdefault(d["jogo"], {})
            k = round(d["odd"], 2)
            if k not in opcoes or d["p"] > opcoes[k]["p"]:
                opcoes[k] = d
    estados = {(0, 1.0): (1.0, 1.0, [])}
    for opcoes in por_jogo.values():  # no máximo um jogador por jogo
        for p, odd, pernas in list(estados.values()):
            if len(pernas) == 5:
                continue
            for d in opcoes.values():
                np_, no = p * d["p"], odd * d["odd"]
                k = (len(pernas) + 1, min(round(no, 2), 15.0))
                if k not in estados or np_ > estados[k][0]:
                    estados[k] = (np_, no, pernas + [d])
    melhor = {}
    for p, odd, pernas in estados.values():
        n = len(pernas)
        if n and odd >= minimos[n] - 0.005 and p > melhor.get(n, (0, []))[0]:
            melhor[n] = (p, pernas)
    return melhor


def mostrar_principal(partidas):
    melhor = principais(partidas)
    st.markdown("### Apostas destaque do dia")
    if not melhor:
        st.info("Hoje nenhuma aposta destaque passou nos filtros.")
        return
    nomes = {1: "Simples", 2: "Dupla", 3: "Tripla", 4: "Múltipla de 4", 5: "Múltipla de 5"}
    tamanhos = sorted(melhor)
    for aba, n in zip(st.tabs([nomes[n] for n in tamanhos]), tamanhos):
        p, pernas = melhor[n]
        itens = "".join(
            f'<div class="duelo" style="margin:14px 0"><img src="{foto(d)}" alt="">'
            f'<div><b>{escape(d["nome"])}</b><h2>{d["mercado"]} mais de {d["linha"]}</h2>'
            f'<span class="local">{d["jogo"]} · {escape(d["hora"])}</span></div>'
            f'<img src="{escudo(d["sigla"])}" alt=""></div>{grafico(d)}'
            for d in pernas)
        with aba:
            st.html(f'<div class="jogo" style="border:3px solid #ffc83d;max-width:720px;margin:auto">'
                    f'<h2>{nomes[n]}</h2>{itens}'
                    f'<div class="hora" style="font-size:22px">Só vale se a casa pagar {1 / p:.2f} ou mais</div>'
                    f'<div>Chance estimada: {p:.0%}</div></div>')


def sugestoes(partidas, fator):
    nome = f"sugestoes_{int(fator * 100)}.json"
    try:
        with open(nome, encoding="utf-8") as f:
            salvo = json.load(f)
        if salvo["data"] == today.isoformat():
            return salvo["lista"]
    except (OSError, ValueError, KeyError):
        pass
    if not liberado():
        return []
    lista = destaques(partidas, fator)
    if lista:
        with open(nome, "w", encoding="utf-8") as f:
            json.dump({"data": today.isoformat(), "lista": lista}, f, default=lambda o: o.item())
    return lista


with tab_apostas:
    topo_apostas = st.container()
    if odds_do_dia(today.isoformat()):
        st.caption("Usando linhas e odds de DraftKings/FanDuel como referência.")
    else:
        st.caption("Odds de mercado indisponíveis: usando estimativas do app.")
    st.subheader("Destaques mais consistentes de hoje")
    st.caption("Só aposte se a odd da casa for MAIOR que a odd mínima. "
               "Confira lesões antes: o app não recebe esse dado.")
    perfil = st.radio("Perfil", ["Segura", "Equilibrada", "Ousada (odd alta)"], horizontal=True)
    fator = {"Segura": 0.8, "Equilibrada": 1.0, "Ousada (odd alta)": 1.25}[perfil]
    try:
        partidas = [j for j in api_get("games", {"dates[]": today.isoformat(), "per_page": 100})
                    if j.get("status", "").startswith("20")]
        if not partidas:
            st.info("Não há jogos de hoje por começar.")
        else:
            cartoes = ""
            melhores = sugestoes(partidas, fator)
            combinadas = multiplas(melhores)
            if combinadas:
                st.markdown("#### Múltiplas prontas")
                st.html(f'<div class="grade">{combinadas}</div>')
                st.markdown("#### Individuais")
            for d in melhores[:12]:
                cartoes += (
                    f'<div class="jogo"><div class="duelo">'
                    f'<img src="https://cdn.nba.com/headshots/nba/latest/1040x760/{d["id"]}.png" alt="">'
                    f'<div><b>{escape(d["nome"])}</b><span class="local">{d["jogo"]}</span></div>'
                    f'<img src="{escudo(d["sigla"])}" alt=""></div>'
                    f'<h2>{d["mercado"]} mais de {d["linha"]}</h2>'
                    f'{grafico(d)}<div>{d["dez"]} de 10 acima da linha</div>'
                    f'<div class="local">Média 10: {d["media"]:.1f} · Média 5: {d["cinco"]:.1f} · '
                    f'{d["minutos"]:.0f} min · chance est. {d["p"]:.0%}</div>'
                    f'<div class="hora">Odd mínima: {1 / d["p"]:.2f}</div>'
                    f'<div>{"Odd " + d["casa_odd"] + ": " + format(d["odd"], ".2f") if d["casa_odd"] else ""}</div>'
                    f'<div class="local">{escape(d["hora"])}<br>{d["arena"]}</div></div>')
            if cartoes:
                st.html(f'<div class="grade">{cartoes}</div>')
            else:
                st.info("Nenhum jogador passou nos filtros hoje.")
    except Exception as erro:
        st.error(f"Não foi possível montar os destaques: {erro}")


MARCAS = (("PTS", "points", "Pontos"), ("REB", "reboundsTotal", "Rebotes"), ("AST", "assists", "Assistências"))


ODD_MINIMA_SIMPLES = 2.50


def liberado():
    """As apostas do dia saem às 14:00 de Brasília."""
    return datetime.now(BRASILIA) >= datetime(today.year, today.month, today.day, 14, tzinfo=BRASILIA)


def trio(partidas, minima=ODD_MINIMA_SIMPLES, usados=(), fatores=(0.5, 0.65, 0.8, 0.9, 1.0)):
    """Pontos, rebotes e assistências de um só jogador."""
    dados = liga().sort_values("GAME_DATE", ascending=False)
    fora, odds_reais, melhor = fora_hoje(), odds_do_dia(today.isoformat()), None
    jogos = {j[lado]["abbreviation"]: j for j in partidas for lado in ("visitor_team", "home_team")}
    ultimo = dados.groupby("TEAM_ABBREVIATION").GAME_DATE.max()
    for pid, g in dados.groupby("PLAYER_ID", sort=False):
        sigla = g.iloc[0].TEAM_ABBREVIATION
        if sigla not in jogos or pid in fora or int(pid) in usados or len(g) < 10 or g.head(10).MIN.mean() < 24:
            continue
        if g.iloc[0].GAME_DATE != ultimo[sigla]:
            continue
        medias = g.head(10)[["PTS", "REB", "AST"]].mean()
        if medias.PTS < 10 or medias.REB < 3 or medias.AST < 2:
            continue
        reais = odds_reais.get(chave_nome(g.iloc[0].PLAYER_NAME), {}) if minima == ODD_MINIMA_SIMPLES else {}
        opcoes = []
        for sig in ("PTS", "REB", "AST"):
            linhas = ([reais[sig][0]] if sig in reais else
                      sorted({max(0.5, int(medias[sig] * f) - 0.5) for f in fatores}))
            base = ajustados(g, sig)
            opcoes.append([(linha, (base > linha).to_numpy()) for linha in linhas])
        for l1, a1 in opcoes[0]:
            for l2, a2 in opcoes[1]:
                for l3, a3 in opcoes[2]:
                    juntas = a1 & a2 & a3
                    ano = (juntas.sum() + 1) / (len(juntas) + 2)
                    dez = (juntas[:10].sum() + 1) / 12
                    p = 0.6 * ano + 0.4 * dez
                    if p <= 1 / minima and (melhor is None or p > melhor[0]):
                        melhor = (p, pid, g.iloc[0].PLAYER_NAME, sigla, (l1, l2, l3))
    if not melhor:
        return None
    p, pid, nome, sigla, linhas = melhor
    j = jogos[sigla]
    jogo = f'{j["visitor_team"]["abbreviation"]} @ {j["home_team"]["abbreviation"]}'
    pernas = [dict(id=int(pid), nome=nome, sigla=sigla, mercado=mercado, linha=float(linha),
                   jogo=jogo, hora=horario(j)) for mercado, linha in zip(("Pontos", "Rebotes", "Assistências"), linhas)]
    return {"p": float(p), "odd": float(1 / p), "mercado": False, "pernas": pernas}


def apostas_salvas():
    """Guarda as apostas destaque do dia para continuarem na tela durante os jogos."""
    ordem = ("Simples", "Dupla", "Tripla", "Múltipla de 4", "Múltipla de 5",
             "Combo 5 (A)", "Combo 5 (B)", "Combo 10 (A)", "Combo 10 (B)", "Combo 20 (A)", "Combo 20 (B)")
    iso = today.isoformat()
    try:
        with open("historico.json", encoding="utf-8") as f:
            h = json.load(f)
    except (OSError, ValueError):
        h = {}
    anotadas = {a["tipo"]: a for a in h.values() if a["data"] == iso and a["tipo"] in ordem}
    try:
        with open("apostas_do_dia.json", encoding="utf-8") as f:
            d = json.load(f)
        do_arquivo = d["grupos"] if d["data"] == iso else {}
    except (OSError, ValueError, KeyError):
        do_arquivo = {}
    antigo = any("Simples" in g and len(g["Simples"]["pernas"]) != 3 for g in (anotadas, do_arquivo))
    partidas = None
    if antigo:
        partidas = api_get("games", {"dates[]": iso, "per_page": 100})
        # formato antigo só é refeito se nenhum jogo do dia começou
        if partidas and all(j.get("status", "").startswith("20") for j in partidas):
            h = {k: a for k, a in h.items() if not (a["data"] == iso and a["tipo"] in ordem)}
            with open("historico.json", "w", encoding="utf-8") as f:
                json.dump(h, f, ensure_ascii=False)
            anotadas, do_arquivo = {}, {}
    if anotadas:
        return {t: {"p": anotadas[t].get("p", 1 / anotadas[t]["odd"]), "odd": anotadas[t]["odd"],
                    "mercado": anotadas[t].get("mercado", False), "pernas": anotadas[t]["pernas"]}
                for t in ordem if t in anotadas}
    if do_arquivo:
        return do_arquivo
    if not liberado():
        return {}
    if partidas is None:
        partidas = api_get("games", {"dates[]": iso, "per_page": 100})
    partidas = [j for j in partidas if j.get("status", "").startswith("20")]
    melhor = principais(partidas) if partidas else {}
    nomes = {2: "Dupla", 3: "Tripla", 4: "Múltipla de 4", 5: "Múltipla de 5"}
    grupos = {}
    simples = trio(partidas) if partidas else None
    if simples:
        grupos["Simples"] = simples
    for n in sorted(melhor):
        if n in nomes:
            grupos[nomes[n]] = {"p": float(melhor[n][0]), "odd": math.prod(x["odd"] for x in melhor[n][1]),
                                "mercado": all(x["casa_odd"] for x in melhor[n][1]), "pernas": [
                dict(id=int(x["id"]), nome=x["nome"], sigla=x["sigla"], mercado=x["mercado"],
                     linha=float(x["linha"]), jogo=x["jogo"], hora=x["hora"]) for x in melhor[n][1]]}
    usados = {simples["pernas"][0]["id"]} if simples else set()
    for minima in (5, 10, 20):
        for letra in ("A", "B"):
            combo = trio(partidas, minima, usados, (0.65, 0.8, 1.0, 1.15, 1.3, 1.5)) if partidas else None
            if combo:
                grupos[f"Combo {minima} ({letra})"] = combo
                usados.add(combo["pernas"][0]["id"])
    if grupos:
        with open("apostas_do_dia.json", "w", encoding="utf-8") as f:
            json.dump({"data": iso, "grupos": grupos}, f)
    return grupos


def salvar(d):
    with open("palpite.json", "w", encoding="utf-8") as f:
        json.dump(d, f)


def obter_palpite():
    """Um jogador por dia, com três linhas, guardado para o Telegram e o ao vivo."""
    d = None
    try:
        with open("palpite.json", encoding="utf-8") as f:
            d = json.load(f)
        if d["data"] != today.isoformat():
            d = None
    except (OSError, ValueError, KeyError):
        d = None
    simples = apostas_salvas().get("Simples")
    if not simples or len(simples["pernas"]) != 3:
        return None
    x = simples["pernas"][0]
    siglas = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}
    linhas = {siglas[y["mercado"]]: y["linha"] for y in simples["pernas"]}
    if d is None or d.get("id") != x["id"] or d.get("linhas") != linhas:
        d = dict(data=today.isoformat(), id=x["id"], nome=x["nome"], sigla=x["sigla"],
                 jogo=x.get("jogo", x["sigla"]), hora=x.get("hora", ""), linhas=linhas,
                 p=simples["p"], odd=simples["odd"], enviados=[])
        salvar(d)
    return d


def fonte(tamanho):
    try:
        return ImageFont.truetype("arialbd.ttf", tamanho)
    except OSError:
        return ImageFont.load_default(size=tamanho)


@st.cache_data(ttl=86400, show_spinner=False)
def baixar_foto(jogador_id):
    r = requests.get(f"https://cdn.nba.com/headshots/nba/latest/1040x760/{jogador_id}.png", timeout=15)
    r.raise_for_status()
    return r.content


def progresso(d, e):
    partes = []
    for sig, campo, _ in MARCAS:
        partes.append(min(e.get(campo, 0) / (int(d["linhas"][sig]) + 1), 1))
    return sum(partes) / 3


def odd_de(d):
    """Odd da aposta; se ela não foi salva, calcula pelo histórico do jogador."""
    if d.get("odd"):
        return float(d["odd"])
    if d.get("p"):
        return 1 / d["p"]
    try:
        g = liga()
        g = g[g.PLAYER_ID == d["id"]]
        juntas = None
        for sig, linha in d["linhas"].items():
            acertos = g[sig] > linha
            juntas = acertos if juntas is None else juntas & acertos
        return 1 / chance(juntas)
    except Exception:
        return None


def card_png(d, e, placar, estado):
    L, A = 1080, 1350
    cor_time = globals().get("CORES", {}).get(d.get("sigla"), "#6b35c9")
    pct = progresso(d, e)
    cor_nivel = nivel(pct * 100)[0]
    base = Image.new("RGB", (L, A), "#0b0c1a")

    # fundo: brilho na cor do time e linhas de quadra
    luz = Image.new("RGB", (L, A), "#0b0c1a")
    t = ImageDraw.Draw(luz)
    t.ellipse((-200, -350, 900, 620), fill=cor_time)
    t.ellipse((600, 850, 1500, 1700), fill="#3b2a8c")
    base = Image.blend(base, luz.filter(ImageFilter.GaussianBlur(170)), 0.75)
    linhas = Image.new("RGBA", (L, A), (0, 0, 0, 0))
    q = ImageDraw.Draw(linhas)
    q.ellipse((240, 90, 840, 690), outline=(255, 255, 255, 28), width=4)
    q.ellipse((360, 210, 720, 570), outline=(255, 255, 255, 20), width=4)
    q.line((0, 390, L, 390), fill=(255, 255, 255, 18), width=4)
    base.paste(linhas, (0, 0), linhas)
    t = ImageDraw.Draw(base, "RGBA")

    def pilula(caixa_, texto, fundo, cor_texto, tamanho=28):
        t.rounded_rectangle(caixa_, (caixa_[3] - caixa_[1]) // 2, fill=fundo)
        t.text(((caixa_[0] + caixa_[2]) / 2, (caixa_[1] + caixa_[3]) / 2), texto, font=fonte(tamanho),
               fill=cor_texto, anchor="mm")

    t.text((54, 62), "ANÁLISES DO VITIN", font=fonte(34), fill="white", anchor="lm")
    topo = f"{placar}  |  {estado}" if estado else placar
    largura = int(t.textlength(topo, font=fonte(26))) + 56
    pilula((L - 54 - largura, 36, L - 54, 90), topo, (255, 255, 255, 35), "white", 26)

    # foto dentro do anel
    t.ellipse((310, 130, 770, 590), fill=(255, 255, 255, 18))
    t.arc((310, 130, 770, 590), 0, 360, fill=(255, 255, 255, 45), width=16)
    if pct:
        t.arc((310, 130, 770, 590), -90, -90 + 360 * pct, fill=cor_nivel, width=16)
    try:
        rosto = Image.open(BytesIO(baixar_foto(d["id"]))).convert("RGBA")
        rosto = ImageOps.fit(rosto, (420, 420), centering=(0.5, 0.2))
        mascara = Image.new("L", (420, 420), 0)
        ImageDraw.Draw(mascara).ellipse((0, 0, 419, 419), fill=255)
        base.paste(rosto, (330, 150), ImageChops.multiply(mascara, rosto.getchannel("A")))
    except Exception:
        iniciais = "".join(p[0] for p in d["nome"].split()[:2])
        t.text((540, 360), iniciais, font=fonte(130), fill="white", anchor="mm")
    pilula((440, 562, 640, 620), f"{pct:.0%}", cor_nivel, "#0b0c1a", 34)

    tamanho = 74
    while t.textlength(d["nome"].upper(), font=fonte(tamanho)) > L - 100 and tamanho > 36:
        tamanho -= 4
    t.text((540, 690), d["nome"].upper(), font=fonte(tamanho), fill="white", anchor="mm")
    odd = odd_de(d)
    if odd:
        pilula((350, 750, 730, 822), f"ODD ESTIMADA {odd:.2f}", "#ffc83d", "#14100a", 32)

    y = 858
    nomes = {"PTS": "PONTOS", "REB": "REBOTES", "AST": "ASSISTÊNCIAS"}
    for sig, campo, _ in MARCAS:
        alvo, atual = int(d["linhas"][sig]) + 1, e.get(campo, 0)
        bateu = atual >= alvo
        cor = "#4ade80" if bateu else "#38d9c4"
        t.rounded_rectangle((54, y, L - 54, y + 118), 28, fill=(255, 255, 255, 24))
        t.text((90, y + 40), f"{nomes[sig]}  {alvo}+", font=fonte(34), fill="white", anchor="lm")
        t.text((L - 90, y + 40), f"{atual}/{alvo}", font=fonte(46), fill=cor, anchor="rm")
        t.text((L - 260, y + 40), "BATEU" if bateu else f"faltam {alvo - atual}", font=fonte(26),
               fill=cor, anchor="rm")
        t.rounded_rectangle((90, y + 78, L - 90, y + 96), 9, fill=(255, 255, 255, 30))
        if atual:
            t.rounded_rectangle((90, y + 78, 90 + max(18, int((L - 180) * min(atual / alvo, 1))), y + 96), 9, fill=cor)
        y += 134

    resumo = (f"{minutos_de(e)} min   FG {e.get('fieldGoalsMade', 0)}/{e.get('fieldGoalsAttempted', 0)}   "
              f"3PT {e.get('threePointersMade', 0)}/{e.get('threePointersAttempted', 0)}   "
              f"Faltas {e.get('foulsPersonal', 0)}")
    t.text((540, 1282), resumo if minutos_de(e) else "Aguardando o jogo começar", font=fonte(28),
           fill="#c5cbef", anchor="mm")
    t.text((540, 1322), "Estimativa do app, sem garantia", font=fonte(20), fill="#8f96c4", anchor="mm")
    saida = BytesIO()
    base.save(saida, "PNG")
    return saida.getvalue()


def mandar_foto(d, e, placar, estado, titulo):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return "Falta configurar o Telegram no arquivo .env."
    try:
        r = requests.post(f"https://api.telegram.org/bot{token}/sendPhoto",
                          data={"chat_id": chat, "caption": legenda(d, e, placar, estado, titulo)},
                          files={"photo": ("card.png", card_png(d, e, placar, estado), "image/png")},
                          timeout=30)
    except Exception:
        return "Não foi possível enviar agora."
    return "Enviado!" if r.ok else f"O Telegram recusou o envio (código {r.status_code})."


def ler_lista():
    try:
        with open("acompanhados.json", encoding="utf-8") as f:
            return [d for d in json.load(f) if d["data"] == today.isoformat()]
    except (OSError, ValueError, KeyError):
        return []


def salvar_lista(lista):
    with open("acompanhados.json", "w", encoding="utf-8") as f:
        json.dump(lista, f)


def nivel(pct):
    for minimo, cor, texto in ((100, "#4ade80", "BATEU TUDO"), (75, "#ff4fa3", "QUASE LÁ"),
                               (50, "#ff9f43", "METADE DO CAMINHO"), (25, "#38d9c4", "AQUECENDO")):
        if pct >= minimo:
            return cor, texto
    return "#8f96c4", "COMEÇANDO"


def minutos_de(e):
    return int(e.get("minutesCalculated", "PT0M")[2:-1] or 0)


def ritmo(e, campo):
    """Projeção simples: mantém a produção por minuto até 34 minutos."""
    m = minutos_de(e)
    return f"{e.get(campo, 0) / m * max(m, 34):.0f}" if m >= 5 else "—"


def falta(d, e):
    partes = [f"{int(d['linhas'][s]) + 1 - e.get(c, 0)} {s}" for s, c, _ in MARCAS
              if e.get(c, 0) < int(d["linhas"][s]) + 1]
    return " • ".join(partes) or "nada, bateu tudo"


def resumo_jogo(e):
    return (f"{minutos_de(e)} min | FG {e.get('fieldGoalsMade', 0)}/{e.get('fieldGoalsAttempted', 0)} | "
            f"3PT {e.get('threePointersMade', 0)}/{e.get('threePointersAttempted', 0)} | "
            f"LL {e.get('freeThrowsMade', 0)}/{e.get('freeThrowsAttempted', 0)} | "
            f"Faltas {e.get('foulsPersonal', 0)}")


def legenda(d, e, placar, estado, titulo):
    linhas = [f"{titulo}: {d['nome']} " + "/".join(str(int(v) + 1) for v in d["linhas"].values()),
              f"{placar} • {estado}", f"Falta pra bater: {falta(d, e)}"]
    for sig, campo, _ in MARCAS:
        alvo, atual = int(d["linhas"][sig]) + 1, e.get(campo, 0)
        situacao = "BATEU " if atual >= alvo else f"FALTAM {alvo - atual}"
        linhas.append(f"{sig}: {atual}/{alvo} — {situacao} (ritmo ~{ritmo(e, campo)})")
    linhas.append(f"{resumo_jogo(e)}")
    odd = odd_de(d)
    if odd:
        linhas.insert(1, f"ODD ESTIMADA: {odd:.2f} (calculada pelo app, não é da casa)")
    return "\n".join(linhas)


def aviso_placar(placar, estado):
    m = re.match(r"\w+ (\d+) x (\d+)", placar or "")
    if m and re.search(r"[34]º quarto", estado or "") and abs(int(m[1]) - int(m[2])) >= 20:
        return ('<div style="background:#5a1f2e;border:1px solid #ff7b8a;border-radius:8px;padding:6px 10px;'
                f'margin:6px 0">Jogo decidido ({abs(int(m[1]) - int(m[2]))} pontos): o titular pode ir para o banco.</div>')
    return ""


def cartao_vivo(d, e, placar, estado):
    pct = progresso(d, e) * 100
    cor, texto = nivel(pct)
    marcos = "".join(f'<div style="flex:1;text-align:center;border:1px solid {cor};border-radius:7px;'
                     f'padding:4px;opacity:{1 if pct >= m else .3}">{m}%</div>' for m in (25, 50, 75, 100))
    quadros = "".join(
        f'<div style="background:#ffffff0f;border-radius:8px;padding:6px;text-align:center">'
        f'<div style="color:#aab3e0;font-size:10px">{n}</div><b>{v}</b></div>'
        for n, v in (("TEMPO", f"{minutos_de(e)}'"),
                     ("FG", f"{e.get('fieldGoalsMade', 0)}/{e.get('fieldGoalsAttempted', 0)}"),
                     ("3PT", f"{e.get('threePointersMade', 0)}/{e.get('threePointersAttempted', 0)}"),
                     ("LL", f"{e.get('freeThrowsMade', 0)}/{e.get('freeThrowsAttempted', 0)}"),
                     ("FALTAS", e.get("foulsPersonal", 0)), ("ERROS", e.get("turnovers", 0))))
    barras = ""
    for sig, campo, _ in MARCAS:
        alvo, atual = int(d["linhas"][sig]) + 1, e.get(campo, 0)
        c = "#4ade80" if atual >= alvo else "#38d9c4"
        sit = "BATEU!" if atual >= alvo else f"FALTAM {alvo - atual}"
        barras += (f'<div style="background:#ffffff0f;border-radius:9px;padding:8px 10px;margin-top:6px">'
                   f'<div style="display:flex;justify-content:space-between;gap:6px"><b>{sig} {alvo}+</b>'
                   f'<span style="color:{c}">{atual}/{alvo} · ritmo ~{ritmo(e, campo)} · {sit}</span></div>'
                   f'<div style="height:6px;background:#ffffff1a;border-radius:6px;margin-top:6px">'
                   f'<div style="height:6px;width:{min(atual / alvo, 1) * 100:.0f}%;background:{c};border-radius:6px">'
                   f'</div></div></div>')
    return f'''<div style="background:linear-gradient(150deg,#131a3d,#1f1140);border:2px solid {cor};
border-radius:14px;padding:12px;color:#fff;font:13px system-ui,sans-serif">
<div style="display:flex;gap:10px;align-items:center">
 <img src="{foto(d)}" alt="" style="width:60px;height:60px;border-radius:50%;object-fit:cover;border:2px solid {cor}">
 <div style="flex:1"><b style="font-size:17px">{escape(d["nome"])}</b><br>
 <span style="color:{cor}">{texto}</span><br><span style="color:#aab3e0">{escape(placar)} · {escape(estado)}</span></div>
 <b style="font-size:24px;color:{cor}">{pct:.0f}%</b></div>
<div style="display:flex;gap:5px;margin:8px 0">{marcos}</div>
{aviso_placar(placar, estado)}
<div style="margin-bottom:8px"><b>Falta:</b> {falta(d, e)}</div>
<div style="display:grid;grid-template-columns:repeat(6,1fr);gap:4px">{quadros}</div>{barras}</div>'''


def situacao_jogo(d, jogos, caixas):
    for j in jogos:
        a, h = j["awayTeam"], j["homeTeam"]
        if d["sigla"] not in (a["teamTricode"], h["teamTricode"]):
            continue
        if j["gameStatus"] == 1:
            return {}, f'{a["teamTricode"]} @ {h["teamTricode"]}', traduzir(j["gameStatusText"]), 1
        gid = j["gameId"]
        if gid not in caixas:
            caixas[gid] = caixa(gid)
        e = next((p["statistics"] for lado in ("awayTeam", "homeTeam")
                  for p in caixas[gid][lado]["players"] if p["personId"] == d["id"]), {})
        placar = f'{a["teamTricode"]} {a["score"]} x {h["score"]} {h["teamTricode"]}'
        return e, placar, traduzir(j["gameStatusText"]), j["gameStatus"]
    return {}, d["sigla"], "aguardando o jogo", 0


@st.fragment(run_every=30)
def painel():
    lista = ler_lista()
    try:
        palpite = obter_palpite()
    except Exception:
        palpite = None
    if palpite and not any(d["id"] == palpite["id"] for d in lista) and st.session_state.get("removido") != palpite["id"]:
        lista.insert(0, dict(palpite))
        salvar_lista(lista)
    if not lista:
        st.info("Nenhum jogador sendo acompanhado. Adicione um acima.")
        return
    try:
        jogos = jogos_de_hoje()
    except Exception:
        jogos = []
        st.warning("Placar indisponível. Nova tentativa em 30 segundos.")
    caixas, colunas = {}, st.columns(2)
    for i, d in enumerate(lista):
        with colunas[i % 2]:
            try:
                e, placar, estado, fase = situacao_jogo(d, jogos, caixas)
            except Exception:
                e, placar, estado, fase = {}, d["sigla"], "dados indisponíveis", 0
            st.html(cartao_vivo(d, e, placar, estado))
            a, b = st.columns(2)
            if a.button("Enviar foto", key=f"env{d['id']}"):
                st.toast(mandar_foto(d, e, placar, estado, f"RADAR {progresso(d, e):.0%}"))
            if b.button("Remover", key=f"rem{d['id']}"):
                st.session_state.removido = d["id"]
                salvar_lista([x for x in lista if x["id"] != d["id"]])
                st.rerun()
            novas = [m for m in (25, 50, 75, 100) if progresso(d, e) * 100 >= m and m not in d["enviados"]]
            if fase > 1 and novas and mandar_foto(
                    d, e, placar, estado, f"RADAR {max(novas)}% - {nivel(max(novas))[1]}") == "Enviado!":
                d["enviados"] += novas
                salvar_lista(lista)
    st.caption("Atualiza a cada 30 segundos. Deixe a página aberta para receber os avisos.")


def adicionar_jogador():
    with st.expander("Acompanhar mais um jogador"):
        try:
            g = liga().sort_values("GAME_DATE", ascending=False)
        except Exception:
            st.warning("Lista de jogadores indisponível.")
            return
        nomes = g.drop_duplicates("PLAYER_ID").set_index("PLAYER_ID").PLAYER_NAME.sort_values().to_dict()
        pid = st.selectbox("Jogador", list(nomes), index=None, format_func=nomes.get, key="novo_id")
        linhas = {}
        for col, (sig, _, nome) in zip(st.columns(3), MARCAS):
            padrao = 0.5
            if pid:
                padrao = max(0.5, int(g[g.PLAYER_ID == pid].head(10)[sig].mean() * 0.8) - 0.5)
            linhas[sig] = col.number_input(f"{nome}: linha", 0.5, 80.5, padrao, 1.0, key=f"n{sig}{pid}")
        if st.button("Acompanhar", disabled=not pid):
            lista = [d for d in ler_lista() if d["id"] != int(pid)]
            lista.append(dict(data=today.isoformat(), id=int(pid), nome=nomes[pid], linhas=linhas,
                              sigla=g[g.PLAYER_ID == pid].iloc[0].TEAM_ABBREVIATION, enviados=[]))
            salvar_lista(lista)


def enviar_telegram():
    try:
        d = obter_palpite()
    except Exception:
        return "Não foi possível montar o palpite."
    if not d:
        return "Sem palpite disponível agora."
    resultado = mandar_foto(d, {}, d["jogo"], d["hora"], "PALPITE DO DIA")
    if resultado == "Enviado!":
        with open("ultimo_envio.txt", "w") as f:
            f.write(today.isoformat())
    return resultado


@st.fragment(run_every=30)
def minhas_ao_vivo():
    try:
        with open("historico.json", encoding="utf-8") as f:
            minhas = [(k, a) for k, a in json.load(f).items() if a["tipo"] == "Minha aposta"
                      and (a["data"] >= today.isoformat() or a["resultado"] == "Pendente")]
    except (OSError, ValueError):
        minhas = []
    if not minhas:
        return
    st.markdown("### Minhas apostas")
    try:
        jogos = jogos_de_hoje()
    except Exception:
        jogos = []
    caixas, campos = {}, {"Pontos": "points", "Rebotes": "reboundsTotal", "Assistências": "assists"}
    for chave, a in minhas:
        html = ""
        for x in a["pernas"]:
            try:
                e, placar, estado, _ = situacao_jogo(x, jogos if a["data"] == today.isoformat() else [], caixas)
            except Exception:
                e, placar, estado = {}, x["sigla"], "dados indisponíveis"
            alvo, atual = int(x["linha"]) + 1, x.get("feito", e.get(campos[x["mercado"]], 0))
            cor = "#4ade80" if atual >= alvo else "#38d9c4"
            html += (f'<div class="perna" style="display:block"><img src="{foto(x)}" alt="" style="width:40px;'
                     f'height:40px;border-radius:50%;object-fit:cover;vertical-align:middle"> <b>{escape(x["nome"])}</b> '
                     f'{x["mercado"]} {alvo}+ <b style="float:right;color:{cor}">{atual}/{alvo}</b><br>'
                     f'<small>{escape(x.get("jogo", placar))} · {escape(placar)} · {escape(estado)}</small>'
                     f'<div style="height:7px;background:#ffffff1a;border-radius:7px;margin-top:6px"><div style="height:7px;'
                     f'width:{min(atual / alvo, 1) * 100:.0f}%;background:{cor};border-radius:7px"></div></div></div>')
        st.html(f'<style>{CSS}</style><div class="card" style="margin-bottom:12px"><b>{a["data"][8:]}/{a["data"][5:7]} · '
                f'R$ 10 · odd {a["odd"]:.2f} · {a["resultado"]}</b>{html}</div>')
        if pode_cancelar(a):
            botao_cancelar(chave, a, "vivo")


with tab_vivo:
    minhas_ao_vivo()
    st.subheader("Ao vivo")
    adicionar_jogador()
    painel()

with tab_tg:
    st.write("O palpite do dia é enviado na primeira vez que você abre o app em cada dia.")
    if st.button("Enviar agora"):
        st.info(enviar_telegram())

try:
    with open("ultimo_envio.txt") as f:
        ultimo = f.read()
except OSError:
    ultimo = ""
if os.getenv("TELEGRAM_BOT_TOKEN") and ultimo != today.isoformat() and liberado():
    st.toast(enviar_telegram())


CORES = dict(x.split("=") for x in (
    "ATL=#e03a3e BOS=#00a551 BKN=#bbbbbb CHA=#00a3b4 CHI=#ce1141 CLE=#b8315a DAL=#2f7fe0 DEN=#fec524 "
    "DET=#d9304f GSW=#ffc72c HOU=#e0234e IND=#fdbb30 LAC=#4f86e8 LAL=#8b5cd6 MEM=#7d9fd3 MIA=#f9a01b "
    "MIL=#2e9e5b MIN=#78be20 NOP=#c8a96a NYK=#f58426 OKC=#2aa3e8 ORL=#2b9be0 PHI=#3b82f6 PHX=#e56020 "
    "POR=#e03a3e SAC=#8f5fd0 SAS=#c4ced4 TOR=#d91e45 UTA=#a78bfa WAS=#e8485c").split())


def explicar(d, coluna, jogos):
    """Selo de confiança e os fatos que ajudam a julgar a aposta."""
    g = liga()
    meus = g[g.PLAYER_ID == d["id"]].sort_values("GAME_DATE", ascending=False)
    if meus.empty:
        return ""
    desvio = float(meus.head(10).MIN.std(ddof=0))
    if len(meus) >= 20 and desvio < 5:
        selo_c, cor = "Confiança alta", "#4ade80"
    elif len(meus) >= 10 and desvio < 7:
        selo_c, cor = "Confiança média", "#ffc83d"
    else:
        porque = (f"só {len(meus)} jogos no ano" if len(meus) < 10 else f"minutos variam muito (cerca de {desvio:.0f} por jogo)")
        selo_c, cor = f"Confiança baixa: {porque}", "#ff7b8a"
    extra = ""
    itens = [f"Minutos nos últimos 5: {meus.head(5).MIN.mean():.0f} (no ano: {meus.MIN.mean():.0f})"]
    for j in jogos:
        casa, fora = j["homeTeam"]["teamTricode"], j["awayTeam"]["teamTricode"]
        if d["sigla"] not in (casa, fora):
            continue
        adv = fora if d["sigla"] == casa else casa
        itens.append(("Joga em casa" if d["sigla"] == casa else "Joga fora") + f" contra {adv}")
        nomes_stat = {"PTS": "pontos", "REB": "rebotes", "AST": "assistências"}
        cedidos = g.assign(adv=g.MATCHUP.str[-3:]).groupby(["adv", "GAME_ID"])[coluna].sum().groupby("adv").mean()
        if adv in cedidos.index:
            posicao = int(cedidos.rank(ascending=False, method="min")[adv])
            extra += (f'<div style="margin-top:6px"><img class="mini" src="{escudo(adv)}" alt=""> '
                      f'{adv} cede {cedidos[adv]:.1f} {nomes_stat[coluna]} por jogo '
                      f'({posicao}º que mais cede; média da liga {cedidos.mean():.1f})</div>')
        antes = meus[meus.MATCHUP.str[-3:] == adv]
        itens.append(f"Contra {adv} no ano: " + (", ".join(str(int(v)) for v in antes[coluna])
                                                 if not antes.empty else "ainda não jogou"))
    ausentes = [p for j in escalacoes(today.strftime("%Y%m%d"))
                for t in (j.get("awayTeam", {}), j.get("homeTeam", {}))
                if t.get("teamAbbreviation") == d["sigla"]
                for p in t.get("players", []) if p.get("rosterStatus") == "Inactive"]
    do_time = g[g.TEAM_ABBREVIATION == d["sigla"]]
    fichas, poucos = [], []
    for p in ausentes:
        com_ele = set(do_time[do_time.PLAYER_ID == p["personId"]].GAME_ID)
        if not com_ele:
            continue
        sem = meus[(meus.TEAM_ABBREVIATION == d["sigla"]) & ~meus.GAME_ID.isin(com_ele)]
        if len(sem) < 3:
            poucos.append(p["playerName"])
            continue
        fichas.append((len(sem), f'<div style="background:#ffffff0f;border-radius:12px;padding:8px 12px">'
                       f'<img class="mini" src="{foto({"id": p["personId"]})}" alt=""> '
                       f'<b>{escape(p["playerName"])}</b> fora<br><small>sem ele: {sem[coluna].mean():.1f} '
                       f'em {len(sem)} jogos</small></div>'))
    if fichas:
        fichas.sort(reverse=True)
        extra += ('<div style="display:grid;grid-template-columns:repeat(auto-fit,minmax(230px,1fr));'
                  'gap:8px;margin-top:8px">' + "".join(f for _, f in fichas[:3]) + "</div>")
    resto = len(fichas) - 3
    if resto > 0 or poucos:
        extra += (f'<small style="color:#aab3e0">Também fora: {max(resto, 0) + len(poucos)} '
                  'jogador(es) com menos peso ou pouca amostra.</small>')
    if not ausentes:
        itens.append("Nenhum companheiro informado como fora")
    return (f'<div style="margin-top:8px"><b style="color:{cor}">● {selo_c}</b>'
            f'<div style="color:#c5cbef;font-size:.9em"><b>Contexto:</b> {escape(" · ".join(itens))}</div>{extra}</div>')


def avisar_desfalques(grupos, fora):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return
    try:
        with open("alertas.json", encoding="utf-8") as f:
            feitos = json.load(f)
    except (OSError, ValueError):
        feitos = []
    for g in grupos.values():
        for x in g["pernas"]:
            marca = f"{today.isoformat()}|{x['id']}"
            if x["id"] in fora and marca not in feitos:
                r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20, data={
                    "chat_id": chat, "text": f"Atenção: {x['nome']} aparece como FORA. Há aposta salva com ele hoje."})
                if r.ok:
                    feitos.append(marca)
                    with open("alertas.json", "w", encoding="utf-8") as f:
                        json.dump(feitos, f)


def mostrar_dia(dia, apostas):
    """Apostas de um dia anterior, com o que cada jogador fez."""
    try:
        g = liga()
        g = g[g.GAME_DATE.str[:10] == dia]
    except Exception:
        st.warning("Estatísticas indisponíveis agora.")
        return
    cores = {"Green": "#4ade80", "Red": "#ff7b8a"}
    for a in apostas:
        linhas = ""
        for x in a["pernas"]:
            alvo = int(x["linha"]) + 1
            jogo = g[g.PLAYER_ID == x["id"]]
            if jogo.empty:
                texto, cor = "sem dados (não jogou ou ainda não saiu)", "#aab3e0"
            else:
                feito = int(jogo.iloc[0][{"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}[x["mercado"]]])
                texto = f"{feito}/{alvo} · " + ("BATEU" if feito >= alvo else "Não bateu")
                cor = "#4ade80" if feito >= alvo else "#ff7b8a"
            linhas += (f'<div class="perna"><span><img src="{foto(x)}" alt="" style="width:40px;height:40px;'
                       f'border-radius:50%;object-fit:cover;vertical-align:middle"> <b>{escape(x["nome"])}</b> '
                       f'{x["mercado"]} {alvo}+</span><b style="color:{cor}">{texto}</b></div>')
        st.html(f'<style>{CSS}</style><div class="card" style="margin-bottom:12px"><h3 style="margin:0">'
                f'{escape(a["tipo"])} · <span style="color:{cores.get(a["resultado"], "#ffc83d")}">'
                f'{a["resultado"]}</span></h3>{linhas}</div>')


@st.cache_data(ttl=600, show_spinner=False)
def analise(pid, sigla, coluna, linha, confrontos):
    g = liga()
    hist = g[g.PLAYER_ID == pid].sort_values("GAME_DATE", ascending=False).head(10)
    jogos = [{"awayTeam": {"teamTricode": a}, "homeTeam": {"teamTricode": h}} for a, h in confrontos]
    motivo = explicar({"id": pid, "sigla": sigla}, coluna, jogos)
    return [int(v) for v in hist[coluna]], float(hist.MIN.mean()), motivo


def cartao_aposta(d, jogos, caixas, fora, campos):
    try:
        e, placar, estado, fase = situacao_jogo(d, jogos, caixas)
    except Exception:
        e, placar, estado, fase = {}, d["sigla"], "dados indisponíveis", 0
    alvo, atual = int(d["linha"]) + 1, e.get(campos[d["mercado"]], 0)
    if d["id"] in fora:
        sit, cor = "FORA DO JOGO", "#ff7b8a"
    elif atual >= alvo:
        sit, cor = "BATEU", "#4ade80"
    elif fase == 3:
        sit, cor = "Não bateu", "#ff7b8a"
    else:
        sit, cor = f"Faltam {alvo - atual}", "#38d9c4"
    pct = min(atual / alvo, 1) * 100
    time_cor = CORES.get(d["sigla"], "#38d9c4")
    st.html(f'''<div style="background:linear-gradient(150deg,#161d45,#22144a);border:2px solid {time_cor};
border-radius:16px;padding:14px;color:#fff;display:flex;gap:12px;align-items:center;font:15px system-ui,sans-serif">
<img src="{foto(d)}" alt="" style="width:72px;height:72px;border-radius:50%;object-fit:cover;border:2px solid {time_cor}">
<div style="flex:1"><b style="font-size:19px">{escape(d["nome"])}</b><br>{d["mercado"]} {alvo}+<br>
<small style="color:#aab3e0">{escape(placar)} · {escape(estado)}</small><br>
<b style="color:{cor}">{atual}/{alvo} · {sit}</b></div>
<div style="width:74px;height:74px;border-radius:50%;display:grid;place-items:center;
background:conic-gradient({cor} {pct:.0f}%,#ffffff1a 0)"><div style="width:56px;height:56px;border-radius:50%;
background:#1a1a47;display:grid;place-items:center;font-weight:800">{pct:.0f}%</div></div></div>
{aviso_placar(placar, estado)}''')
    with st.expander(f"Análise: {d['nome']} · {d['mercado']}"):
        coluna = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}[d["mercado"]]
        try:
            confrontos = tuple((j["awayTeam"]["teamTricode"], j["homeTeam"]["teamTricode"]) for j in jogos)
            valores, minutos, motivo = analise(d["id"], d["sigla"], coluna, d["linha"], confrontos)
            st.html(grafico({"ult": valores[::-1], "linha": d["linha"]}))
            st.caption(f"{sum(v > d['linha'] for v in valores)} de {len(valores)} acima da linha · "
                       f"média {sum(valores) / len(valores):.1f} · {minutos:.0f} min (mais antigo à esquerda)")
            if motivo:
                st.html(f'<div style="color:#fff">{motivo}</div>')
        except Exception:
            st.caption("Análise indisponível agora.")


@st.fragment(run_every=30)
def apostas_ao_vivo():
    st.markdown("### Apostas destaque do dia, ao vivo")
    try:
        with open("historico.json", encoding="utf-8") as f:
            anotadas = list(json.load(f).values())
    except (OSError, ValueError):
        anotadas = []
    dias = sorted({a["data"] for a in anotadas if a["data"] <= today.isoformat()} | {today.isoformat()}, reverse=True)
    escolhido = st.selectbox("Dia dos jogos", dias, key=f"dia_apostas{today}",
                             format_func=lambda d: f"{d[8:]}/{d[5:7]}" + (" (hoje)" if d == today.isoformat() else ""))
    if escolhido != today.isoformat():
        mostrar_dia(escolhido, [a for a in anotadas if a["data"] == escolhido])
        return
    try:
        grupos = apostas_salvas()
    except Exception as erro:
        st.warning(f"Não foi possível montar as apostas: {erro}")
        return
    if not grupos:
        st.info("As apostas do dia saem às 14:00 (Brasília), com os jogos que ainda não começaram.")
        return
    try:
        jogos = jogos_de_hoje()
    except Exception:
        jogos = []
    fora, caixas = fora_hoje(), {}
    try:
        avisar_desfalques(grupos, fora)
    except Exception:
        pass
    campos = {"Pontos": "points", "Rebotes": "reboundsTotal", "Assistências": "assists"}
    for aba, (nome, g) in zip(st.tabs(list(grupos)), grupos.items()):
        with aba:
            st.caption(f'Odd {"de mercado" if g.get("mercado") else "estimada"}: {g.get("odd", 1 / g["p"]):.2f} · '
                       f'chance estimada antes do jogo: {g["p"]:.0%}')
            colunas = st.columns(2)
            for n, d in enumerate(g["pernas"]):
                with colunas[n % 2]:
                    cartao_aposta(d, jogos, caixas, fora, campos)
    st.caption(f"Atualizado às {datetime.now(BRASILIA):%H:%M:%S} (Brasília). Nova busca a cada 30 segundos.")


with topo_apostas:
    apostas_ao_vivo()

def tabela_time(t):
    linhas = []
    for p in sorted(t["players"], key=lambda p: (p.get("starter") != "1", p.get("status") == "INACTIVE")):
        e = p.get("statistics", {})
        if p.get("status") == "INACTIVE":
            situacao = "Fora"
        elif p.get("oncourt") == "1":
            situacao = "Em quadra"
        else:
            situacao = "Titular" if p.get("starter") == "1" else "Banco"
        linhas.append({"Foto": foto({"id": p["personId"]}), "Jogador": p["name"], "Situação": situacao,
                       "MIN": int(e.get("minutesCalculated", "PT0M")[2:-1] or 0), "PTS": e.get("points", 0),
                       "REB": e.get("reboundsTotal", 0), "AST": e.get("assists", 0)})
    st.dataframe(linhas, hide_index=True, column_config={"Foto": st.column_config.ImageColumn("")})


def alternar_jogo(chave):
    st.session_state.jogo_aberto = None if st.session_state.get("jogo_aberto") == chave else chave


def detalhes_jogo(dia, siglas, placar, escalado):
    """Estatísticas do jogo escolhido; antes de começar, mostra a escalação."""
    gid = (placar or {}).get("gameId") or (escalado or {}).get("gameId")
    jogo = None
    if gid and (dia < today or (placar and placar["gameStatus"] > 1)):
        try:
            jogo = caixa(gid)
        except Exception:
            st.warning("Estatísticas indisponíveis agora. Nova tentativa em 30 segundos.")
            return
    if jogo:
        x, y = jogo["awayTeam"], jogo["homeTeam"]
        st.markdown(f"### {siglas[0]} {x['score']} x {y['score']} {siglas[1]} · {traduzir(jogo['gameStatusText'])}")
        for aba, t, sigla in zip(st.tabs(list(siglas)), (x, y), siglas):
            with aba:
                st.html(f'<img src="{escudo(sigla)}" width="56" alt="">')
                tabela_time(t)
        return
    if not escalado:
        st.info("A escalação deste jogo ainda não está disponível.")
        return
    st.markdown(f"### {siglas[0]} @ {siglas[1]} · escalação")
    for col, t, sigla in zip(st.columns(2), (escalado.get("awayTeam", {}), escalado.get("homeTeam", {})), siglas):
        with col:
            st.html(f'<img src="{escudo(sigla)}" width="56" alt=""> <b style="color:#fff">{sigla}</b>')
            jogadores = t.get("players", [])
            titulares = [p for p in jogadores if p.get("position") and p.get("rosterStatus") != "Inactive"]
            certo = titulares and all(p.get("lineupStatus") == "Confirmed" for p in titulares)
            st.markdown("**Titulares " + ("confirmados" if certo else "prováveis") + "**")
            st.dataframe([{"Foto": foto({"id": p["personId"]}), "Jogador": p.get("playerName"),
                           "Posição": p.get("position")} for p in titulares],
                         hide_index=True, column_config={"Foto": st.column_config.ImageColumn("")})
            st.caption("Banco: " + (", ".join(p.get("playerName", "") for p in jogadores
                       if not p.get("position") and p.get("rosterStatus") != "Inactive") or "—"))
            st.caption("Fora: " + (", ".join(p.get("playerName", "") for p in jogadores
                       if p.get("rosterStatus") == "Inactive") or "nenhum informado"))


@st.fragment(run_every=30)
def quadro_jogos():
    dia = st.date_input("Data", value=today, format="DD/MM/YYYY")
    try:
        partidas = api_get("games", {"dates[]": dia.isoformat(), "per_page": 100})
    except Exception as erro:
        st.error(f"Não foi possível carregar os jogos: {erro}")
        partidas = []
    try:
        ao_vivo = {(g["awayTeam"]["teamTricode"], g["homeTeam"]["teamTricode"]): g for g in jogos_de_hoje()}
    except Exception:
        ao_vivo = {}
    if not partidas:
        st.info("Nenhum jogo nesta data.")
        return
    escalados = {(j.get("awayTeam", {}).get("teamAbbreviation"), j.get("homeTeam", {}).get("teamAbbreviation")): j
                 for j in escalacoes(dia.strftime("%Y%m%d"))}
    for inicio_linha in range(0, len(partidas), 4):
        aberto = None
        for col, j in zip(st.columns(4), partidas[inicio_linha:inicio_linha + 4]):
            siglas = (j["visitor_team"]["abbreviation"], j["home_team"]["abbreviation"])
            g = ao_vivo.get(siglas) if dia == today else None
            if g and g["gameStatus"] > 1:
                j = dict(j, status=g["gameStatusText"], visitor_team_score=g["awayTeam"]["score"],
                         home_team_score=g["homeTeam"]["score"])
            chave = f"{dia}|{siglas[0]}|{siglas[1]}"
            esta_aberto = st.session_state.get("jogo_aberto") == chave
            with col:
                st.html(cartao(j))
                st.button("Fechar" if esta_aberto else "Ver estatísticas", key=f"ver{chave}",
                          on_click=alternar_jogo, args=(chave,), use_container_width=True)
            if esta_aberto:
                aberto = (siglas, g, escalados.get(siglas))
        if aberto:
            with st.container(border=True):
                detalhes_jogo(dia, *aberto)
    st.caption("O local é a arena do mandante. Jogos em campo neutro podem ser diferentes.")


with tab_jogos:
    quadro_jogos()

VALOR = 10.0
SIGLAS = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}


def ler_json(nome, padrao):
    try:
        with open(nome, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def salvar_historico(h):
    with open("historico.json", "w", encoding="utf-8") as f:
        json.dump(h, f, ensure_ascii=False, indent=1)


def registrar(h):
    """Anota as apostas destaque e o palpite do Telegram de hoje."""
    hoje = today.isoformat()
    salvas = ler_json("apostas_do_dia.json", {})
    if salvas.get("data") == hoje:
        for tipo, g in salvas["grupos"].items():
            h.setdefault(f"{hoje}|{tipo}", dict(data=hoje, tipo=tipo, p=g["p"], mercado=g.get("mercado", False), odd=round(g.get("odd", 1 / g["p"]), 2),
                                                 pernas=g["pernas"], resultado="Pendente"))


def entrou(p):
    """Jogou se o box score marca presença, minutos ou qualquer estatística."""
    e = p.get("statistics", {})
    tempo = str(e.get("minutes") or "") + str(e.get("minutesCalculated") or "")
    return (str(p.get("played")) == "1" or any(c in "123456789" for c in tempo)
            or any(e.get(k, 0) for k in ("points", "reboundsTotal", "assists")))


@st.cache_data(persist="disk", show_spinner=False)
def caixa_final(gid):
    jogo = boxscore.BoxScore(gid).get_dict()["game"]
    if jogo.get("gameStatus") != 3 or not any(
            entrou(p) for lado in ("awayTeam", "homeTeam") for p in jogo[lado]["players"]):
        raise ValueError("jogo ainda não encerrado")  # erro não fica guardado
    return jogo


def resultados_do_dia(data):
    """Box score oficial dos jogos ENCERRADOS de uma data: times e números de cada jogador."""
    ids = {j.get("gameId") for j in escalacoes(data.replace("-", ""))}
    try:
        placar = placar_vivo()
        if placar.get("gameDate") == data:
            ids |= {j["gameId"] for j in placar["games"]}
    except Exception:
        pass
    try:
        g = liga()
        ids |= set(g[g.GAME_DATE.str[:10] == data].GAME_ID)
    except Exception:
        pass
    times, numeros = set(), {}
    for gid in ids - {None}:
        try:
            jogo = caixa_final(gid)
        except Exception:
            continue
        elenco = [p for lado in ("awayTeam", "homeTeam") for p in jogo[lado]["players"]]
        if not any(entrou(p) for p in elenco):
            continue  # box score incompleto: melhor esperar do que anular
        times |= {jogo["awayTeam"]["teamTricode"], jogo["homeTeam"]["teamTricode"]}
        for p in elenco:
            e = p.get("statistics", {})
            numeros[p["personId"]] = {"Pontos": e.get("points", 0), "Rebotes": e.get("reboundsTotal", 0),
                                      "Assistências": e.get("assists", 0)} if entrou(p) else None
    return times, numeros


def conferir(aposta, times, numeros):
    """Green, Red, Anulada ou Pendente; anota o que cada jogador fez."""
    situacoes = []
    for x in aposta["pernas"]:
        x.pop("res", None)
        x.pop("feito", None)
        if x["sigla"] not in times:
            situacoes.append("Pendente")
            continue
        if x["id"] not in numeros:
            situacoes.append("Pendente")
            continue
        if numeros[x["id"]] is None:
            situacoes.append("Anulada")
        else:
            x["feito"] = numeros[x["id"]][x["mercado"]]
            situacoes.append("Green" if x["feito"] > x["linha"] else "Red")
        x["res"] = situacoes[-1]
    for estado in ("Red", "Pendente", "Anulada"):
        if estado in situacoes:
            return estado
    return "Green"


def texto_perna(x):
    base = f"{x['nome']} {x['mercado']} {int(x['linha']) + 1}+"
    if "feito" in x:
        return f"{base} (fez {x['feito']}: {'bateu' if x['res'] == 'Green' else 'não bateu'})"
    return base + (" (não jogou)" if x.get("res") == "Anulada" else " (aguardando)")


def lucro(a):
    if a["resultado"] == "Green":
        return VALOR * ((a.get("odd_casa") or a["odd"]) - 1)
    return -VALOR if a["resultado"] == "Red" else 0.0


def resumo(df):
    validas = df[df.Resultado != "Anulada"]
    fechadas = df[df.Resultado.isin(["Green", "Red"])]
    total = fechadas["Lucro (R$)"].sum()
    itens = (("Apostas", len(df)), ("Apostado", f"R$ {VALOR * len(validas):.2f}"),
             ("Em aberto", f"R$ {VALOR * (df.Resultado == 'Pendente').sum():.2f}"),
             ("Green / Red", f"{(df.Resultado == 'Green').sum()} / {(df.Resultado == 'Red').sum()}"),
             ("Lucro encerrado", f"R$ {total:+.2f}"))
    for col, (nome, v) in zip(st.columns(5), itens):
        col.metric(nome, v)


def com_jogos_encerrados(dados):
    """Soma os jogos já finalizados no placar, antes de entrarem no histórico da liga."""
    placar = placar_vivo()
    linhas = []
    for j in placar["games"]:
        if j["gameStatus"] != 3:
            continue
        jogo = caixa(j["gameId"])
        for lado in ("awayTeam", "homeTeam"):
            for p in jogo[lado]["players"]:
                e = p.get("statistics", {})
                if e.get("minutesCalculated", "PT00M") not in ("PT00M", "PT0M"):
                    linhas.append(dict(GAME_DATE=placar["gameDate"], PLAYER_ID=p["personId"],
                                       TEAM_ABBREVIATION=jogo[lado]["teamTricode"], PTS=e["points"],
                                       REB=e["reboundsTotal"], AST=e["assists"]))
    if not linhas:
        return dados
    novos = pd.DataFrame(linhas)
    repetidos = (dados.GAME_DATE.str[:10] == placar["gameDate"]) & dados.TEAM_ABBREVIATION.isin(novos.TEAM_ABBREVIATION)
    return pd.concat([dados[~repetidos], novos], ignore_index=True)


def enviar_resumo(h):
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return
    feitos = ler_json("resumos.json", [])
    for dia in (today.isoformat(), (today - timedelta(days=1)).isoformat()):
        do_dia = [a for a in h.values() if a["data"] == dia]
        if not do_dia or dia in feitos or any(a["resultado"] == "Pendente" for a in do_dia):
            continue
        linhas = [f"Resumo de {dia[8:]}/{dia[5:7]} (simulação)"]
        linhas += [f"{a['tipo']}: {a['resultado']} ({lucro(a):+.2f})" for a in do_dia]
        linhas.append(f"Saldo do dia: R$ {sum(lucro(a) for a in do_dia):+.2f}")
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage", timeout=20,
                          data={"chat_id": chat, "text": "\n".join(linhas)})
        if r.ok:
            feitos.append(dia)
            with open("resumos.json", "w", encoding="utf-8") as f:
                json.dump(feitos, f)


def teste_no_passado():
    with st.expander("Teste no passado: as chances do app fazem sentido?"):
        if st.button("Rodar o teste (últimos 21 dias de jogos)"):
            try:
                with st.spinner("Testando..."):
                    r = backtest(liga())
                if r:
                    with open("backtest.json", "w", encoding="utf-8") as f:
                        json.dump(r, f)
            except Exception as erro:
                st.error(f"Não foi possível testar: {erro}")
        r = ler_json("backtest.json", None)
        if not r:
            st.caption("Ainda não foi rodado.")
            return
        st.write(f"Método em uso: **{'com ajuste de minutos' if r['metodo'] == 'minutos' else 'sem ajuste de minutos'}**")
        for qual, titulo in (("simples", "Sem ajuste"), ("minutos", "Com ajuste de minutos")):
            x = r[qual]
            st.markdown(f"**{titulo}** · erro {x['erro']:.4f} (quanto menor, melhor)")
            st.dataframe(x["faixas"], hide_index=True)
            st.caption(f"Trio de um jogador escolhido por dia: previa {x['previsto']:.0%}, "
                       f"acertou {x['acertou']} de {x['dias']}.")


def pagina_historico():
    h = ler_json("historico.json", {})
    antes = json.dumps(h, sort_keys=True)
    registrar(h)
    # reconfere a última semana, para corrigir resultados marcados cedo demais
    limite = (today - timedelta(days=7)).isoformat()
    rever = [a for a in h.values() if a["data"] <= today.isoformat()
             and (a["resultado"] == "Pendente" or (a["data"] >= limite and not a.get("oficial")))]
    if st.button("Conferir resultados agora"):
        for a in h.values():
            if a["data"] >= limite:
                a["oficial"] = False
                if a not in rever:
                    rever.append(a)
        caixa.clear()
        placar_vivo.clear()
        escalacoes.clear()
    por_data = {}
    for a in rever:
        try:
            if a["data"] not in por_data:
                por_data[a["data"]] = resultados_do_dia(a["data"])
            times, numeros = por_data[a["data"]]
            if not times:
                continue
            a["resultado"] = conferir(a, times, numeros)
            a["oficial"] = all(x["sigla"] in times for x in a["pernas"])
        except Exception as erro:
            st.warning(f"Não foi possível conferir {a['data']}: {erro}")
    for data, (times, _) in sorted(por_data.items()):
        st.caption(f"{data[8:]}/{data[5:7]}: {len(times) // 2} jogos encerrados conferidos no box score oficial.")
    if json.dumps(h, sort_keys=True) != antes:
        salvar_historico(h)
    try:
        enviar_resumo(h)
    except Exception:
        pass
    teste_no_passado()
    if not h:
        st.info("O histórico começa com as próximas apostas destaque.")
        return

    st.caption("Simulação com R$ 10 por aposta. Sem a odd da casa preenchida, o lucro usa a odd "
               "de referência (de mercado ou, na falta dela, estimada).")
    df = pd.DataFrame([{
        "id": k, "Data": a["data"], "Tipo": a["tipo"],
        "Aposta": " | ".join(texto_perna(x) for x in a["pernas"]),
        "Odd de referência": a["odd"], "Odd da casa": a.get("odd_casa"),
        "Resultado": a["resultado"], "Lucro (R$)": round(lucro(a), 2)} for k, a in h.items()])
    df["Odd da casa"] = df["Odd da casa"].astype(float)

    tipos = st.multiselect("Tipos", sorted(df.Tipo.unique()), default=sorted(df.Tipo.unique()))
    df = df[df.Tipo.isin(tipos)]
    mes = st.selectbox("Mês", sorted(df.Data.str[:7].unique(), reverse=True))
    if not mes:
        return
    do_mes = df[df.Data.str[:7] == mes]
    st.markdown("#### Total do mês")
    resumo(do_mes)

    dia_h = st.selectbox("Dia", sorted(do_mes.Data.unique(), reverse=True))
    do_dia = do_mes[do_mes.Data == dia_h]
    st.markdown("#### Total do dia")
    resumo(do_dia)
    editado = st.data_editor(
        do_dia, hide_index=True, key=f"ed{dia_h}{len(do_dia)}",
        disabled=[c for c in do_dia.columns if c != "Odd da casa"],
        column_config={"id": None, "Odd da casa": st.column_config.NumberColumn(min_value=1.01, step=0.01)})
    for i in do_dia["id"]:
        if pode_cancelar(h[i]):
            botao_cancelar(i, h[i], "hist")
    with st.expander("Conferir jogador por jogador"):
        for i in do_dia["id"]:
            st.markdown(f"**{h[i]['tipo']}: {h[i]['resultado']}**")
            for x in h[i]["pernas"]:
                st.write(texto_perna(x))
    mudou = False
    for _, linha in editado.iterrows():
        nova = None if pd.isna(linha["Odd da casa"]) else float(linha["Odd da casa"])
        if h[linha["id"]].get("odd_casa") != nova:
            h[linha["id"]]["odd_casa"] = nova
            mudou = True
    if mudou:
        salvar_historico(h)
        st.rerun()

    st.markdown("#### Lucro acumulado por tipo")
    fim_ = do_mes[do_mes.Resultado.isin(["Green", "Red"])]
    if not fim_.empty:
        st.line_chart(fim_.pivot_table(index="Data", columns="Tipo", values="Lucro (R$)", aggfunc="sum")
                      .fillna(0).cumsum())
    st.markdown("#### Previsto x real (no mês)")
    fechadas = [h[i] for i in do_mes[do_mes.Resultado.isin(["Green", "Red"])]["id"]]
    if fechadas:
        previsto = sum(a.get("p", 1 / a["odd"]) for a in fechadas) / len(fechadas)
        real = sum(a["resultado"] == "Green" for a in fechadas) / len(fechadas)
        a1, a2, a3 = st.columns(3)
        a1.metric("App previa", f"{previsto:.0%}")
        a2.metric("Acertou de fato", f"{real:.0%}")
        a3.metric("Apostas encerradas", len(fechadas))
        if len(fechadas) < 50:
            st.caption("Com menos de 50 apostas, a diferença ainda pode ser só sorte ou azar.")
    else:
        st.info("Aparece quando houver apostas encerradas.")
    st.markdown("#### Lucro por dia")
    por_dia = do_mes.groupby("Data")["Lucro (R$)"].sum()
    st.bar_chart(por_dia)


with tab_hist:
    pagina_historico()


st.session_state.carregado = (today, relogio.time())


@st.fragment(run_every=60)
def atualizador():
    """Recarrega tudo a cada 5 minutos ou quando vira o dia."""
    dia_carregado, quando = st.session_state.carregado
    if hoje_nba() != dia_carregado or relogio.time() - quando > 300:
        st.rerun()


atualizador()


tema()
