import streamlit as st
from nba_api.stats.endpoints import playergamelog
from nba_api.stats.static import players

MERCADOS = {"Pontos": "PTS", "Rebotes": "REB", "Assistências": "AST"}


@st.cache_data(ttl=3600, show_spinner="Buscando jogos...")
def buscar_jogos(jogador_id, temporada):
    log = playergamelog.PlayerGameLog(
        player_id=jogador_id, season=temporada, timeout=30
    )
    return log.get_data_frames()[0]


def mostrar_aba(temporada):
    st.subheader("Últimos jogos do jogador")
    st.caption(f"Temporada regular {temporada}. Dados do site da NBA via nba_api.")

    with st.form("ultimos"):
        nome = st.text_input("Nome do jogador", placeholder="Ex.: LeBron James")
        colunas = st.columns(3)
        linhas = {
            m: colunas[i].number_input(f"Linha de {m.lower()}", 0.5, 80.5, padrao, 1.0)
            for i, (m, padrao) in enumerate(zip(MERCADOS, [20.5, 4.5, 4.5]))
        }
        buscar = st.form_submit_button("Ver últimos jogos")

    if not buscar:
        return
    if not nome.strip():
        st.warning("Digite o nome de um jogador.")
        return

    achados = players.find_players_by_full_name(nome.strip())
    if not achados:
        st.info("Jogador não encontrado. Confira a grafia.")
        return
    # Dá preferência a quem está em atividade
    achados.sort(key=lambda p: not p["is_active"])
    jogador = achados[0]

    try:
        jogos = buscar_jogos(jogador["id"], temporada).head(10)
    except Exception as erro:
        st.error(f"O site da NBA não respondeu. Tente de novo em alguns minutos. ({erro})")
        return
    if jogos.empty:
        st.info(f"{jogador['full_name']} ainda não tem jogos nesta temporada.")
        return

    st.markdown(f"### {jogador['full_name']}")
    if len(achados) > 1:
        st.caption("Há outros nomes parecidos. Digite o nome completo se não for este.")

    resumo = []
    for mercado, coluna in MERCADOS.items():
        ultimos5 = jogos.head(5)
        passou = int((jogos[coluna] > linhas[mercado]).sum())
        resumo.append({
            "Mercado": mercado,
            "Média 5": round(float(ultimos5[coluna].mean()), 1),
            "Média 10": round(float(jogos[coluna].mean()), 1),
            "Linha": linhas[mercado],
            "Passou da linha": f"{passou} de {len(jogos)}",
        })
    st.dataframe(resumo, hide_index=True)

    tabela = jogos[["GAME_DATE", "MATCHUP", "MIN", "PTS", "REB", "AST"]]
    tabela.columns = ["Data", "Jogo", "Minutos", "Pontos", "Rebotes", "Assistências"]
    st.dataframe(tabela, hide_index=True)
