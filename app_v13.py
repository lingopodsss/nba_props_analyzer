import json
import os
from datetime import date, datetime, timedelta, timezone
from html import escape

import requests
import streamlit as st
from dotenv import load_dotenv
from nba_api.stats.endpoints import leaguegamelog, playergamelog
from nba_api.live.nba.endpoints import boxscore, scoreboard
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
st.set_page_config(page_title="Análises do Vitin", page_icon="🏀", layout="wide")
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


st.html('<div class="capa"><h1>🏀 Análises do Vitin</h1>'
        '<p>Estatísticas, linhas e jogos do dia</p></div>')
tab_apostas, tab_vivo, tab_tg, tab_analise, tab_jogos = st.tabs(["🔥 Apostas do Dia", "🔴 Ao vivo", "📨 Telegram", "📊 Analisar jogador", "📅 Jogos do dia"])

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


@st.cache_data(ttl=1800, show_spinner="Analisando todos os jogadores...")
def liga():
    return leaguegamelog.LeagueGameLog(
        season=TEMPORADA, player_or_team_abbreviation="P", timeout=60).get_data_frames()[0]


@st.cache_data(ttl=1800, show_spinner="Analisando...")
def destaques(partidas, fator):
    dados = liga().sort_values("GAME_DATE", ascending=False)
    lista = []
    for j in partidas:
        casa, fora = j["home_team"]["abbreviation"], j["visitor_team"]["abbreviation"]
        for sigla in (fora, casa):
            ultimo_do_time = dados[dados.TEAM_ABBREVIATION == sigla].GAME_DATE.max()
            for pid, g in dados.groupby("PLAYER_ID", sort=False):
                if g.iloc[0].TEAM_ABBREVIATION != sigla:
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
                    linha = max(0.5, int(media * fator) - 0.5)
                    p = chance(g[col] > linha)
                    dez = int((g.head(10)[col] > linha).sum())
                    opcoes.append((p, dez, mercado, linha, media, col))
                if opcoes:
                    p, dez, mercado, linha, media, col = max(opcoes)
                    lista.append(dict(p=p, dez=dez, mercado=mercado, linha=linha, media=media,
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
            por_jogo.setdefault(d["jogo"], {})[round(d["p"], 2)] = d
    estados = {(0, 1.0): (1.0, [])}
    for opcoes in por_jogo.values():  # no máximo um jogador por jogo
        for p, pernas in list(estados.values()):
            if len(pernas) == 5:
                continue
            for d in opcoes.values():
                novo_p = p * d["p"]
                estados[(len(pernas) + 1, round(novo_p, 3))] = (novo_p, pernas + [d])
    melhor = {}
    for p, pernas in estados.values():
        n = len(pernas)
        if n and p <= 1 / minimos[n] and p > melhor.get(n, (0, []))[0]:
            melhor[n] = (p, pernas)
    return melhor


def mostrar_principal(partidas):
    melhor = principais(partidas)
    st.markdown("### ⭐ Apostas destaque do dia")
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
                    f'<h2>⭐ {nomes[n]}</h2>{itens}'
                    f'<div class="hora" style="font-size:22px">Só vale se a casa pagar {1 / p:.2f} ou mais</div>'
                    f'<div>Chance estimada: {p:.0%}</div></div>')


with tab_apostas:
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
            mostrar_principal(partidas)
            melhores = destaques(partidas, fator)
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
                    f'<div class="local">{escape(d["hora"])}<br>📍 {d["arena"]}</div></div>')
            if cartoes:
                st.html(f'<div class="grade">{cartoes}</div>')
            else:
                st.info("Nenhum jogador passou nos filtros hoje.")
    except Exception as erro:
        st.error(f"Não foi possível montar os destaques: {erro}")


@st.fragment(run_every=30)
def ao_vivo():
    try:
        jogos = [j for j in scoreboard.ScoreBoard().get_dict()["scoreboard"]["games"]
                 if j["gameStatus"] > 1]
    except Exception:
        st.warning("Placar ao vivo indisponível agora.")
        return
    if not jogos:
        st.info("Nenhum jogo em andamento ou encerrado no placar de hoje.")
        return
    nomes = {j["gameId"]: f'{j["awayTeam"]["teamTricode"]} @ {j["homeTeam"]["teamTricode"]}' for j in jogos}
    gid = st.selectbox("Jogo", list(nomes), format_func=nomes.get, key="v_jogo")
    try:
        jogo = boxscore.BoxScore(gid).get_dict()["game"]
    except Exception:
        st.warning("Estatísticas deste jogo ainda indisponíveis.")
        return
    elenco = {p["personId"]: p for lado in ("awayTeam", "homeTeam") for p in jogo[lado]["players"]}
    pid = st.selectbox("Jogador", list(elenco), format_func=lambda i: elenco[i]["name"], key="v_jogador")
    p, e = elenco[pid], elenco[pid]["statistics"]
    minutos = int(e.get("minutesCalculated", "PT0M")[2:-1] or 0)

    barras, feitas = "", []
    for col, (mercado, campo, padrao) in zip(st.columns(3), (
            ("Pontos", "points", 14.5), ("Rebotes", "reboundsTotal", 4.5), ("Assistências", "assists", 4.5))):
        linha = col.number_input(f"{mercado}: linha", 0.5, 80.5, padrao, 1.0, key=f"v_{campo}")
        alvo, atual = int(linha) + 1, e[campo]
        feitas.append(min(atual / alvo, 1))
        if atual >= alvo:
            texto, cor = "BATEU!", "#4ade80"
        else:
            texto, cor = f"Faltam {alvo - atual}", "#38d9c4"
            if jogo["gameStatus"] == 3:
                texto, cor = "Não bateu", "#ff7b8a"
            elif minutos >= 8:
                texto += f" · ritmo ~{atual / minutos * max(minutos, 32):.1f}"
        barras += (f'<div class="perna" style="display:block"><b>{mercado} mais de {linha}</b>'
                   f'<span style="float:right;color:{cor}">{atual} / {alvo} · {texto}</span>'
                   f'<div style="height:10px;background:#ffffff1a;border-radius:9px;margin-top:10px">'
                   f'<div style="height:10px;width:{feitas[-1] * 100:.0f}%;background:{cor};border-radius:9px"></div></div></div>')

    a, h = jogo["awayTeam"], jogo["homeTeam"]
    st.html(f'''<style>{CSS}</style><div class="card">
<div class="topo"><span>{a["teamTricode"]} {a["score"]} x {h["score"]} {h["teamTricode"]}</span>
<span>{escape(jogo["gameStatusText"])}</span></div>
<h2>{escape(p["name"])} · {sum(feitas) / 3:.0%} do caminho</h2>
<p>{minutos} min · {"Titular" if p.get("starter") == "1" else "Reserva"} ·
Arremessos {e["fieldGoalsMade"]}/{e["fieldGoalsAttempted"]} ·
3 pontos {e["threePointersMade"]}/{e["threePointersAttempted"]} ·
Lances livres {e["freeThrowsMade"]}/{e["freeThrowsAttempted"]} ·
Faltas {e["foulsPersonal"]} · Erros {e["turnovers"]}</p>{barras}</div>''')
    st.caption("Atualiza sozinho a cada 30 segundos.")


def obter_palpite():
    """Escolhe o palpite uma vez por dia e guarda, para o ao vivo seguir o mesmo."""
    try:
        with open("palpite.json", encoding="utf-8") as f:
            d = json.load(f)
        if d["data"] == today.isoformat():
            return d
    except (OSError, ValueError, KeyError):
        pass
    partidas = [j for j in api_get("games", {"dates[]": today.isoformat(), "per_page": 100})
                if j.get("status", "").startswith("20")]
    melhor = principais(partidas) if partidas else {}
    if 1 not in melhor:
        return None
    p, (x,) = melhor[1]
    d = dict(data=today.isoformat(), id=int(x["id"]), nome=x["nome"], sigla=x["sigla"], jogo=x["jogo"],
             mercado=x["mercado"], linha=float(x["linha"]), hora=x["hora"], dez=int(x["dez"]), p=float(p))
    with open("palpite.json", "w", encoding="utf-8") as f:
        json.dump(d, f)
    return d


def palpite_do_dia():
    d = obter_palpite()
    if not d:
        return None
    return (f"🏀 Análises do Vitin - palpite do dia\n\n{d['nome']} ({d['jogo']})\n"
            f"{d['mercado']} mais de {d['linha']}\n{d['hora']}\n\n"
            f"{d['dez']} de 10 últimos jogos\nChance estimada: {d['p']:.0%}\nOdd estimada: {1 / d['p']:.2f}\n\n"
            "Estimativa, sem garantia. Não considera lesões.")


@st.fragment(run_every=30)
def acompanhar_palpite():
    try:
        d = obter_palpite()
    except Exception:
        st.warning("Não foi possível montar o palpite agora.")
        return
    if not d:
        st.info("Ainda não há palpite para hoje.")
        return
    e, placar, estado, fase = {}, d["jogo"], d["hora"], 1
    try:
        for j in scoreboard.ScoreBoard().get_dict()["scoreboard"]["games"]:
            a, h = j["awayTeam"], j["homeTeam"]
            if f'{a["teamTricode"]} @ {h["teamTricode"]}' != d["jogo"] or j["gameStatus"] == 1:
                continue
            fase, estado = j["gameStatus"], j["gameStatusText"]
            placar = f'{a["teamTricode"]} {a["score"]} x {h["score"]} {h["teamTricode"]}'
            jogo = boxscore.BoxScore(j["gameId"]).get_dict()["game"]
            for p in jogo["awayTeam"]["players"] + jogo["homeTeam"]["players"]:
                if p["personId"] == d["id"]:
                    e = p["statistics"]
    except Exception:
        st.warning("Dados ao vivo indisponíveis agora. Nova tentativa em 30 segundos.")

    campo = {"Pontos": "points", "Rebotes": "reboundsTotal", "Assistências": "assists"}[d["mercado"]]
    atual, alvo = e.get(campo, 0), int(d["linha"]) + 1
    pct = min(atual / alvo, 1) * 100
    minutos = int(e.get("minutesCalculated", "PT0M")[2:-1] or 0)
    if atual >= alvo:
        status, cor = "✅ BATEU!", "#4ade80"
    elif fase == 3:
        status, cor = "❌ Não bateu", "#ff7b8a"
    else:
        status, cor = f"Faltam {alvo - atual}", "#38d9c4"
    marcos = "".join(
        f'<div style="flex:1;text-align:center;padding:8px;border-radius:10px;border:1px solid {cor};'
        f'opacity:{1 if pct >= m else .3}">{m}%</div>' for m in (25, 50, 75, 100))
    quadros = "".join(
        f'<div class="perna" style="display:block;flex:1;min-width:110px"><small>{nome}</small><br><b>{v}</b></div>'
        for nome, v in (
            ("Minutos", minutos), ("Pontos", e.get("points", 0)), ("Rebotes", e.get("reboundsTotal", 0)),
            ("Assistências", e.get("assists", 0)),
            ("Arremessos", f'{e.get("fieldGoalsMade", 0)}/{e.get("fieldGoalsAttempted", 0)}'),
            ("3 pontos", f'{e.get("threePointersMade", 0)}/{e.get("threePointersAttempted", 0)}'),
            ("Lances livres", f'{e.get("freeThrowsMade", 0)}/{e.get("freeThrowsAttempted", 0)}'),
            ("Faltas", e.get("foulsPersonal", 0))))
    st.html(f'''<style>{CSS}</style>
<div class="card" style="max-width:820px;border:2px solid {cor}">
 <div class="topo"><b>{escape(placar)}</b><b>{escape(estado)}</b></div>
 <div class="meio" style="align-items:center">
  <img src="{foto(d)}" alt="" style="width:130px;height:130px;border-radius:50%;object-fit:cover;border:4px solid {cor}">
  <div class="info"><div class="nome">{escape(d["nome"])}</div>{d["mercado"]} mais de {d["linha"]}
   <div class="linha-num" style="color:{cor}">{atual} / {alvo}</div><b>{status}</b></div>
  <div style="width:110px;height:110px;border-radius:50%;display:grid;place-items:center;
   background:conic-gradient({cor} {pct:.0f}%,#ffffff1a 0)"><div style="width:86px;height:86px;border-radius:50%;
   background:#15163a;display:grid;place-items:center;font-size:24px;font-weight:800">{pct:.0f}%</div></div>
 </div>
 <div style="height:14px;background:#ffffff1a;border-radius:9px"><div style="height:14px;width:{pct:.0f}%;
  background:{cor};border-radius:9px"></div></div>
 <div style="display:flex;gap:8px;margin:12px 0">{marcos}</div>
 <div style="display:flex;gap:8px;flex-wrap:wrap">{quadros}</div>
</div>''')
    if fase == 1:
        st.caption("O jogo ainda não aparece como iniciado.")
    st.caption("Atualiza sozinho a cada 30 segundos.")


def enviar_telegram():
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN", "").strip(), os.getenv("TELEGRAM_CHAT_ID", "").strip()
    if not token or not chat:
        return "Falta configurar o Telegram no arquivo .env."
    try:
        texto = palpite_do_dia()
        if not texto:
            return "Sem palpite disponível agora."
        r = requests.post(f"https://api.telegram.org/bot{token}/sendMessage",
                          data={"chat_id": chat, "text": texto}, timeout=20)
        if not r.ok:
            return f"O Telegram recusou o envio (código {r.status_code})."
    except Exception:
        return "Não foi possível enviar agora."
    with open("ultimo_envio.txt", "w") as f:
        f.write(today.isoformat())
    return "Enviado!"


with tab_vivo:
    st.subheader("Acompanhando o palpite do dia")
    acompanhar_palpite()
    if st.toggle("Acompanhar outro jogador"):
        ao_vivo()

with tab_tg:
    st.write("O palpite do dia é enviado na primeira vez que você abre o app em cada dia.")
    if st.button("Enviar agora"):
        st.info(enviar_telegram())

try:
    with open("ultimo_envio.txt") as f:
        ultimo = f.read()
except OSError:
    ultimo = ""
if os.getenv("TELEGRAM_BOT_TOKEN") and ultimo != today.isoformat() and "tentou" not in st.session_state:
    st.session_state.tentou = True
    st.toast(enviar_telegram())
