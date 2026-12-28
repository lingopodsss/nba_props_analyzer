# NBA Props Analyzer — versão inicial

Aplicação local em Python + Streamlit. Nesta primeira etapa, a aplicação conecta à API BALLDONTLIE para consultar calendário e pesquisar jogadores, conforme os endpoints e permissões disponíveis na sua conta.

## 1. Instalar o Python
Instale Python 3.11 ou superior: https://www.python.org/downloads/
Durante a instalação no Windows, marque **Add Python to PATH**.

## 2. Abrir a pasta no terminal
No Explorador de Arquivos, abra a pasta do projeto. Clique na barra de endereço, digite `cmd` e pressione Enter.

## 3. Criar ambiente e instalar dependências
```bash
py -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

## 4. Criar sua chave de API
Crie uma conta em https://app.balldontlie.io/ e consulte a documentação em https://docs.balldontlie.io/.
Copie sua chave de API.

Faça uma cópia do arquivo `.env.example` e renomeie a cópia para `.env`.
Abra `.env` e substitua o texto de exemplo pela sua chave:
```env
BALLDONTLIE_API_KEY=sua_chave_aqui
```
**Não compartilhe sua chave de API nem publique o arquivo `.env`.**

A API oferece acesso gratuito limitado, mas estatísticas de jogadores por partida e outros dados avançados podem exigir assinatura. Não assine nenhum plano ainda; primeiro vamos validar o que sua conta permite.

## 5. Executar
```bash
streamlit run app.py
```
O navegador abrirá o painel local.

## Próxima etapa
Depois que o painel abrir e a chave estiver configurada, vamos adicionar o histórico de PTS/REB/AST e calcular médias móveis de 5, 10 e 20 partidas. A disponibilidade desse histórico depende do plano e dos endpoints habilitados na API.
