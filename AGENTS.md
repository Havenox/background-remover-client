# Instruções para Agentes — Remoção de Fundo Remota

Este workspace é um cliente fino para o serviço de remoção de fundo na rede local (`http://192.168.18.18:8765`, configurável em `.env` via `BGR_URL`). Todo processamento pesado roda no servidor remoto; aqui só executamos `bgremove.py`.

## Regras para Economizar Tokens e Tempo

- **NÃO** leia `bgremove.py` nem `README.md` durante tarefas normais de remoção de fundo; use diretamente os comandos abaixo.
- **NÃO** escreva `curl`, payloads JSON ou loops de polling na mão; `bgremove.py` já envia em lote, aguarda, baixa os resultados, baixa as prévias e limpa os temporários do servidor.

## Fluxo Obrigatório

1. **Processar (passe inicial em lote):**
   ```bash
   python bgremove.py run "<arquivo_ou_pasta>"
   ```
   *(Salva os `.mov` ProRes 4444 em `<pasta_dos_videos>/removido/` e os PNGs de prévia em `.cache_previews/`.)*

2. **Auditoria visual obrigatória:**
   Abra **cada `preview_png`** retornado pelo comando (`read_file`) e verifique:
   - **Falso positivo:** pegou reflexo em espelho, estatueta, quadro ou outra pessoa ao fundo?
   - **Recorte incompleto:** cortou mão, microfone, calça ou parte da roupa?
   - **Pessoa "voando":** a pessoa está apoiada em mesa/cadeira/balcão que deveria permanecer?
   - **Sujeira/respingos:** sobraram fragmentos em teclado, mesa ou parede?

3. **Decisão:**
   - **Tudo limpo:** encerre e responda à usuária (não rode mais nada).
   - **Algum vídeo com defeito na prévia:** corrija **apenas o vídeo afetado** antes de finalizar:
     - **Caso A (reflexo, estatueta, respingo ou parte cortada):** teste com `points` normalizados (`0.0` a `1.0` relativos ao frame original — o 1º quarto à esquerda na prévia 4-painéis, ou a imagem inteira na prévia de máscara) usando `preview`:
       ```bash
       python bgremove.py preview "<video>" --points "0.56,0.38,+;0.55,0.70,+;0.14,0.45,-"
       ```
       Inspecione o PNG gerado (`read_file`). Se precisar ajustar, repita só o `preview`. Quando estiver perfeito, re-renderize só esse vídeo:
       ```bash
       python bgremove.py run "<video>" --points "0.56,0.38,+;0.55,0.70,+;0.14,0.45,-"
       ```
     - **Caso B (manter mesa, cadeira ou objeto de apoio):** use `--prompt` (em inglês) e opcionalmente `--exclude`:
       ```bash
       python bgremove.py preview "<video>" --prompt "person, wooden table, cup" --exclude "bananas"
       ```
       Valide a prévia e então rode `run` só nesse vídeo com os mesmos argumentos.
     - Se re-renderizou um vídeo, abra o novo `*_preview.png` para confirmar o resultado final.

4. **Originais:** **NUNCA** apague os vídeos originais a menos que a usuária peça explicitamente; se pedir, só apague depois que todos os `.mov` e prévias estiverem validados.

5. **Resposta final (curta e objetiva em português):**
   - Liste os arquivos salvos em `removido/` com link/caminho e tamanho.
   - Informe o tempo total e a média por MB (`total_wall_sec` e `sec_per_mb`).
   - Diga claramente se precisou intervir/reprocessar algum vídeo, qual foi o problema visto na prévia e como foi corrigido.
