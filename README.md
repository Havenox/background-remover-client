# `background-remover-client`

Cliente leve para remover o fundo de vídeos usando o servidor **background-remover** (Docker + RTX 5070) na rede local (`http://192.168.18.18:8765`), sem precisar de GPU ou Docker neste computador.

---

## Como Instalar (Prompt de Inicialização)

1. Clone este repositório no computador de destino e abra a pasta como projeto no seu editor/agente (Antigravity, Cursor, Claude Code, Codex):
   ```bash
   git clone https://github.com/Havenox/background-remover-client.git
   ```
2. No **primeiro chat** dentro deste projeto, copie e envie exatamente o prompt abaixo para o agente preparar tudo automaticamente:

```text
Prepare este computador para usar o background-remover-client seguindo estes passos, pedindo minha confirmação apenas se precisar instalar algo no sistema:

1. Verifique se Python 3 (python ou python3) e curl (curl.exe no Windows ou curl no macOS/Linux) estão disponíveis no PATH. Se o Python 3 não estiver instalado, proponha e execute a instalação (ex.: winget no Windows ou brew no macOS) após eu confirmar.
2. Em macOS/Linux, garanta permissão de execução no script (`chmod +x bgremove.py`). No Windows, confira se o comando `python bgremove.py check` roda sem bloqueios.
3. Teste a conexão com o servidor executando `python bgremove.py check`.
   - Se `http://192.168.18.18:8765` responder com `"ok": true`, está pronto (não precisa criar `.env`, a menos que eu peça outra URL).
   - Se não responder, pergunte qual é a URL/IP do servidor, crie o arquivo `.env` a partir de `.env.example` com `BGR_URL=<url>` e teste `python bgremove.py check` novamente.
4. No final, me confirme resumidamente que está tudo pronto e me lembre que nos próximos chats basta eu pedir algo como: "tira o fundo dos vídeos na pasta C:\caminho\dos\videos".
```

---

## Uso Direto (Opcional, sem Agente)

```bash
# Testar conexão e GPU do servidor
python bgremove.py check

# Remover fundo de 1 vídeo ou de uma pasta inteira (salva em <pasta>/removido)
python bgremove.py run "C:\caminho\videos"

# Prévia rápida de máscara com pontos (+ manter / - excluir)
python bgremove.py preview "C:\caminho\video.mp4" --points "0.56,0.38,+;0.14,0.45,-"
```
