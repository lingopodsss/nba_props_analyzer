' Inicia o Analises do Vitin escondido, sem janela preta
Set shell = CreateObject("WScript.Shell")
pasta = "C:\Users\Administrator\Downloads\nba_props_analyzer"
shell.CurrentDirectory = pasta
shell.Run "cmd /c python -m streamlit run vitin.py --server.headless true --server.address localhost --server.port 8501 > log.txt 2>&1", 0, False
