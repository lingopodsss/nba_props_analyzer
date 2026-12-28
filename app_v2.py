import os
from datetime import date

import requests
import streamlit as st
from dotenv import load_dotenv

from aba_jogador import mostrar_aba
from card_aposta import mostrar_card

load_dotenv()

st.set_page_config(page_title="NBA Props Analyzer", page_icon="🏀", layout="wide")

API_BASE = "https://api.balldontlie.io/v1"
API_KEY = os.getenv("BALLDONTLIE_API_KEY", "").strip()

st.markdown("""
<style>
.stApp { background: #0b0b13; color: #f4f4f8; }
section[data-testid="stSidebar"] { background: #12121e; }
div[data-testid="stMetric"] {
    background: #171727; border: 1px solid #292943;
    padding: 14px; border-radius: 12px;
}
h1, h2, h3 { color: #f5f5ff; }
div.stButton > button, div.stFormSubmitButton > button {
    background: #00d6a0; color: #07130f; border: 0;
    border-radius: 8px; font-weight: 700;
}
</style>
""", unsafe_allow_html=True)


def api_get(endpoint, params=None):
    if not API_KEY:
        raise RuntimeError("API key não configurada. Preencha BALLDONTLIE_API_KEY no arquivo .env.")
    response = requests.get(
        f"{API_BASE}/{endpoint}",
        headers={"Authorization": API_KEY},
        params=params or {},
        timeout=25,
    )
    if response.status_code == 401:
        raise RuntimeError("Chave inválida ou não autorizada. Confira sua API key.")
    if response.status_code == 403:
        raise RuntimeError("Este endpoint exige um plano com acesso pago na BALLDONTLIE.")
    response.raise_for_status()
    return response.json()


st.title("🏀 NBA PROPS ANALYZER")
st.caption("Painel de estatísticas e análise de odds")

if not API_KEY:
    st.warning(
        "Para carregar dados reais, configure uma chave gratuita da BALLDONTLIE. "
        "Veja o passo a passo no arquivo README."
    )

today = date.today()
# A temporada começa em outubro e termina no ano seguinte
inicio = today.year if today.month >= 10 else today.year - 1
col1, col2 = st.columns(2)
col1.metric("TEMPORADA", f"{inicio}-{str(inicio + 1)[-2:]}")
col2.metric("MERCADOS", "PTS • REB • AST")

st.divider()

tab_card, tab_ultimos, tab_games, tab_players, tab_about = st.tabs(
    ["📊 Analisar aposta", "📈 Últimos jogos", "📅 Jogos", "👤 Buscar jogador", "ℹ️ Sobre"]
)

with tab_card:
    st.subheader("Analisar uma múltipla")
    st.caption("Digite os dados e clique em Gerar card. Já vem preenchido com um exemplo.")

    with st.form("analise"):
        c1, c2, c3 = st.columns(3)
        jogador = c1.text_input("Jogador", "Ja Morant")
        time = c2.text_input("Time", "Portland Trail Blazers")
        jogo = c3.text_input("Jogo", "POR @ WAS")

        pernas = []
        exemplos = [
            ("Pontos", 25.5, 3.23, 4.56),
            ("Rebotes", 3.5, 1.93, 2.42),
            ("Assistências", 7.5, 2.76, 3.23),
        ]
        for mercado, linha, odd, justa in exemplos:
            a, b, c = st.columns(3)
            pernas.append({
                "mercado": mercado,
                "linha": a.number_input(f"{mercado}: linha", 0.5, 80.5, linha, 1.0),
                "odd": b.number_input(f"{mercado}: odd", 1.01, 1000.0, odd, 0.01),
                "justa": c.number_input(f"{mercado}: odd justa", 1.01, 1000.0, justa, 0.01),
            })

        d1, d2 = st.columns(2)
        odd_sgp = d1.number_input("Odd da múltipla", 1.01, 10000.0, 20.00, 0.01)
        justa_sgp = d2.number_input("Odd justa da múltipla", 1.01, 10000.0, 21.51, 0.01)
        fora = st.text_input("Desfalques (separe por vírgula)", "")
        gerar = st.form_submit_button("Gerar card")

    if gerar:
        desfalques = [n.strip() for n in fora.split(",") if n.strip()]
        mostrar_card(jogador or "Jogador", time, jogo, pernas,
                     odd_sgp, justa_sgp, desfalques)

with tab_ultimos:
    mostrar_aba(f"{inicio}-{str(inicio + 1)[-2:]}")

with tab_games:
    st.subheader("Calendário da NBA")
    selected_date = st.date_input("Data dos jogos", value=today)
    if st.button("Buscar jogos", key="games"):
        try:
            data = api_get("games", {"dates[]": selected_date.isoformat(), "per_page": 100})
            games = data.get("data", [])
            if not games:
                st.info("Nenhum jogo encontrado para esta data.")
            else:
                for game in games:
                    home = game.get("home_team", {}).get("full_name", "Mandante")
                    away = game.get("visitor_team", {}).get("full_name", "Visitante")
                    status = game.get("status", "Status indisponível")
                    st.markdown(f"**{away} @ {home}**  \n`{status}`")
                    st.divider()
        except Exception as exc:
            st.error(f"Não foi possível carregar os jogos: {exc}")

with tab_players:
    st.subheader("Pesquisar jogador")
    player_name = st.text_input("Nome do jogador", placeholder="Ex.: LeBron James")
    if st.button("Pesquisar jogador", key="players"):
        if not player_name.strip():
            st.warning("Digite o nome de um jogador.")
        else:
            try:
                data = api_get("players", {"search": player_name.strip(), "per_page": 25})
                players = data.get("data", [])
                if not players:
                    st.info("Nenhum jogador encontrado.")
                else:
                    for player in players:
                        full_name = f"{player.get('first_name', '')} {player.get('last_name', '')}".strip()
                        team = player.get("team") or {}
                        st.write(f"**{full_name}** — {team.get('full_name', 'Time não informado')}")
            except Exception as exc:
                st.error(f"Não foi possível pesquisar: {exc}")

with tab_about:
    st.subheader("O que entra nas próximas versões")
    st.markdown("""
    - Médias dos últimos 20 jogos.
    - Projeções estatísticas com explicação dos cálculos.
    - Gráficos de consistência e desempenho.

    **Nota:** o app não executa transações. Valor esperado e projeções são estimativas, não garantias.
    """)
    st.caption("Dados sujeitos à disponibilidade e aos limites da API utilizada.")
