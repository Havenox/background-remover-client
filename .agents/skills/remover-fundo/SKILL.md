---
name: remover-fundo
description: Configura pastas de entrada/saída e remove o fundo de vídeos usando o serviço remoto background-remover na rede local, com auditoria visual obrigatória das prévias, correção cirúrgica quando necessário e purga segura apenas da pasta de entrada após aprovação. Use sempre que pedirem para remover/tirar fundo de vídeos ou alterar as pastas de entrada/saída.
---

# Remover Fundo de Vídeos (Remoto)

Use sempre `python bgremove.py` na raiz deste repositório para economizar tokens:

1. **Pastas não configuradas ou pedido para alterar pastas:**
   - Pergunte à usuária via modal/pergunta interativa no chat (`ask_question` orientando digitar o caminho completo em "Outro", ou diretamente no chat se não houver modal) qual é a **pasta de entrada** e qual é a **pasta de saída**.
   - Grave em `.env` com `python bgremove.py config --input-dir "<entrada>" --output-dir "<saida>" --create-dirs`.

2. **Execução inicial (`mode=auto`):**
   - Sem caminho específico: `python bgremove.py run` (usa `BGR_INPUT_DIR` e salva `<nome>_sem_fundo.mov` em `BGR_OUTPUT_DIR`).
   - Com caminho específico ou objetos extras pedidos pela usuária: passe o caminho e/ou `--prompt "person, ..."` (em inglês).

3. **Auditoria visual obrigatória:**
   - Leia cada `preview_png` retornado no JSON usando `read_file`.
   - Verifique: reflexo em espelho, estatueta/quadro tratado como pessoa, mão/microfone/calça cortada, pessoa "voando" sem mesa/cadeira, ou respingos em teclado/objetos.

4. **Auto-correção (somente nos vídeos com defeito):**
   - Teste antes no frame 0: `python bgremove.py preview "<video>" --points "x,y,+;x,y,-"` ou `--prompt "person, ..." --exclude "..."`.
   - O servidor já aplica fechamento morfológico padrão (`morph_close=9`, `fill_holes=3000`) para evitar buracos em roupas escuras/objetos. Se o vídeo tiver recortes vazados finos legítimos (ex.: óculos transparentes, renda, alça ou vão entre dedos), sobrescreva com `--morph-close 0 --fill-holes 0`.
   - Leia o PNG gerado (`read_file`); quando estiver limpo, rode `python bgremove.py run "<video>" ...` com os mesmos flags para sobrescrever o `.mov` na saída e valide o novo `*_preview.png`.

5. **Regras de Purga:**
   - **Saída (`BGR_OUTPUT_DIR`):** NUNCA apague automaticamente; só apague se a usuária pedir explicitamente.
   - **Entrada (`BGR_INPUT_DIR`):** SOMENTE após todos os vídeos do lote estarem salvos e aprovados na inspeção visual sem precisar mais correções, rode `python bgremove.py purge-input` para deixar a pasta de entrada limpa.

6. **Resposta final:** curta em português com arquivos salvos, tempo total e `s/MB`, confirmação da limpeza da entrada e relato de eventuais correções manuais.
