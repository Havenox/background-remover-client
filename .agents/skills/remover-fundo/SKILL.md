---
name: remover-fundo
description: Remove o fundo de vídeos (.mp4/.mov) usando o serviço remoto background-remover na rede local, com validação visual automática das prévias e correção cirúrgica por pontos ou prompt quando necessário. Use sempre que pedirem para remover ou tirar o fundo de vídeos.
---

# Remover Fundo de Vídeos (Remoto)

Siga o protocolo mínimo de tokens usando `python bgremove.py` na raiz deste repositório:

1. **Execução inicial (`mode=auto`):**
   - Para pasta ou lista de vídeos: `python bgremove.py run "<pasta_ou_videos>"`
   - Se a usuária pediu explicitamente para manter objetos (ex.: mesa/cadeira/xícara), já passe `--prompt "person, ..."` (em inglês).
   - Se pediu pasta de saída diferente, passe `--out-dir "<pasta>"`.

2. **Inspeção visual obrigatória:**
   - Leia cada `preview_png` retornado no JSON usando `read_file`.
   - Procure por: reflexos em espelho, estatuetas/quadros segmentados como pessoa, microfones/mãos/pernas cortados, pessoa "voando" sem apoio de mesa/cadeira, ou respingos em teclados/objetos.

3. **Auto-correção (somente nos clipes com defeito):**
   - Ajuste primeiro sem renderizar o vídeo inteiro:
     - Pontos (`+` manter, `-` remover, coordenadas `0..1`):
       `python bgremove.py preview "<video>" --points "x,y,+;x,y,-"`
     - Texto (em inglês):
       `python bgremove.py preview "<video>" --prompt "person, ..." --exclude "..."`
   - Confira o PNG de prévia gerado (`read_file`). Quando estiver limpo, rode `python bgremove.py run "<video>" ...` com os mesmos parâmetros para sobrescrever o `.mov` final e valide o novo `*_preview.png`.

4. **Originais e Resposta:**
   - Só apague originais se a usuária pediu explicitamente e após validar as saídas.
   - Responda em português de forma curta: arquivos gerados, tempo total (`s`) e por MB (`s/MB`), e se houve alguma intervenção manual.
