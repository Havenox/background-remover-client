# `background-remover-client`

Cliente leve para remover o fundo de vídeos usando o servidor **background-remover** (Docker + RTX 5070) na rede local (`http://192.168.18.18:8765`), sem precisar de GPU ou Docker neste computador.

---

## Como Instalar (Prompt de Inicialização)

1. Clone este repositório no computador de destino e abra a pasta como projeto no seu editor/agente (Antigravity, Cursor, Claude Code, Codex):
   ```bash
   git clone https://github.com/Havenox/background-remover-client.git
   ```
2. No **primeiro chat** dentro deste projeto, copie e envie exatamente o prompt abaixo para o agente preparar o ambiente e perguntar suas pastas:

```text
Prepare este computador para usar o background-remover-client seguindo estes passos:

1. Verifique se Python 3 (python ou python3) e curl (curl.exe no Windows ou curl no macOS/Linux) estão disponíveis no PATH. Se o Python 3 não estiver instalado, proponha e execute a instalação (ex.: winget no Windows ou brew no macOS) após minha confirmação.
2. Em macOS/Linux, dê permissão de execução ao script (`chmod +x bgremove.py`). No Windows, confira se `python bgremove.py --help` executa normalmente.
3. Teste a conexão com o servidor executando `python bgremove.py check`.
   - Se o servidor padrão (`http://192.168.18.18:8765`) não responder, me pergunte qual é a URL/IP do servidor antes de seguir.
4. Exiba no chat uma pergunta/modal interativa (`ask_question`, orientando a digitar o caminho completo na opção "Outro" caso apareça como múltipla escolha — ou pergunte diretamente no chat se você não tiver ferramenta de modal) pedindo para eu informar:
   - O caminho completo da **pasta de entrada** (onde vou colocar os vídeos para remover o fundo)
   - O caminho completo da **pasta de saída** (onde os vídeos com fundo removido serão salvos)
5. Assim que eu informar os caminhos (e confirmar caso alguma pasta precise ser criada), salve a configuração no `.env` executando:
   `python bgremove.py config --input-dir "<pasta_entrada>" --output-dir "<pasta_saida>" --create-dirs`
   (incluindo `--url "<url>"` se foi usada uma URL diferente da padrão) e rode `python bgremove.py check` novamente para validar tudo.
6. Ao finalizar, me confirme que está tudo pronto e me lembre que:
   - Nos próximos chats basta eu pedir algo como "remove o fundo dos vídeos".
   - Quando terminar e validar a remoção, você limpa apenas a pasta de entrada (nunca a de saída).
   - Se eu quiser trocar as pastas depois, basta eu pedir "quero alterar as pastas".
```

---

## Como Usar no Dia a Dia

* **Remover fundos:** coloque os `.mp4` na sua **pasta de entrada** configurada, abra um novo chat neste projeto e peça: *"remove o fundo dos vídeos"*.
  * O agente processa, confere visualmente as prévias, corrige automaticamente se algo sair fora do lugar (ex.: reflexo ou objeto indesejado), salva `<nome>_sem_fundo.mov` na **pasta de saída** e limpa a **pasta de entrada** ao final.
  * Os arquivos da **pasta de saída nunca são apagados automaticamente** — você remove manualmente quando quiser (ou se pedir explicitamente).
* **Trocar as pastas:** diga no chat *"quero alterar as pastas"* e o agente vai pedir os novos caminhos e atualizar o `.env`.

---

## Comandos Diretos (Opcional, via Terminal)

```bash
# Ver configuração atual / gravar pastas
python bgremove.py config --show
python bgremove.py config --input-dir "C:\Videos\entrada" --output-dir "C:\Videos\saida" --create-dirs

# Testar conexão, GPU e pastas configuradas
python bgremove.py check

# Processar pasta de entrada configurada
python bgremove.py run

# Limpar originais já entregues na saída
python bgremove.py purge-input
```
