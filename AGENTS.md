# Instruções para Agentes — Remoção de Fundo Remota

Este workspace é um cliente leve para o serviço de remoção de fundo na rede local (`http://192.168.18.18:8765`), configurado em `.env` (`BGR_URL`, `BGR_INPUT_DIR`, `BGR_OUTPUT_DIR`). Todo processamento pesado roda no servidor remoto; aqui só executamos `bgremove.py`.

## Regras para Economizar Tokens e Tempo

- **NÃO** leia `bgremove.py` nem `README.md` durante uso normal; execute diretamente os comandos de `python bgremove.py`.
- **NÃO** escreva `curl`, payloads JSON ou loops de polling na mão; `bgremove.py` já gerencia tudo.

## Configuração e Alteração das Pastas

- Se `python bgremove.py config --show` mostrar `configured: false`, **ou** se a usuária pedir para **alterar/trocar/mudar as pastas** (entrada ou saída):
  1. Abra a pergunta interativa/modal no chat (`ask_question`, orientando a digitar o caminho em "Outro" — ou peça diretamente no chat se não houver ferramenta de modal) solicitando o **caminho completo da pasta de entrada** e o **caminho completo da pasta de saída**.
  2. Salve no repositório (`.env`) com:
     ```bash
     python bgremove.py config --input-dir "<pasta_entrada>" --output-dir "<pasta_saida>" --create-dirs
     ```
  3. Confirme as pastas salvas e encerre (ou prossiga se ela também pediu para remover vídeos agora).

## Fluxo Obrigatório de Remoção

1. **Executar o lote da pasta de entrada:**
   ```bash
   python bgremove.py run
   ```
   *(Se a usuária indicar um arquivo ou pasta específica fora da padrão, passe o caminho como argumento. Os vídeos prontos saem como `<nome>_sem_fundo.mov` na pasta de saída e as prévias ficam em `.cache_previews/`.)*

2. **Auditoria visual obrigatória:**
   Abra **cada `preview_png`** retornado pelo comando (`read_file`) e verifique:
   - **Falso positivo:** pegou reflexo em espelho, estatueta, quadro ou outra pessoa ao fundo?
   - **Recorte incompleto:** cortou mão, microfone, calça ou parte da roupa?
   - **Pessoa "voando":** a pessoa está apoiada em mesa/cadeira/balcão que deveria permanecer?
   - **Sujeira/respingos:** sobraram fragmentos em teclado, mesa ou parede?

3. **Auto-correção (somente nos clipes com defeito):**
   - **Caso A (reflexo, estatueta, respingo ou parte cortada):** teste com `points` normalizados (`0.0` a `1.0` relativos ao frame original — o 1º quarto à esquerda na prévia 4-painéis, ou a imagem inteira na prévia de máscara):
     ```bash
     python bgremove.py preview "<video>" --points "0.56,0.38,+;0.55,0.70,+;0.14,0.45,-"
     ```
     Inspecione o PNG gerado (`read_file`). Quando estiver perfeito, re-renderize só esse vídeo sobrescrevendo o `.mov` na saída:
     ```bash
     python bgremove.py run "<video>" --points "0.56,0.38,+;0.55,0.70,+;0.14,0.45,-"
     ```
   - **Caso B (manter mesa, cadeira ou objeto de apoio):** teste com `--prompt` (em inglês) e opcionalmente `--exclude`:
     ```bash
     python bgremove.py preview "<video>" --prompt "person, wooden table, cup" --exclude "bananas"
     ```
     Valide a prévia e rode `run` só nesse vídeo com os mesmos argumentos.
   - **Caso C (recortes vazados finos — ex.: óculos transparentes, renda, alça ou vão entre dedos):** o servidor já aplica por padrão fechamento morfológico (`morph_close=9`, `fill_holes=3000`) para evitar buracos em roupas escuras/objetos. Se fechar um vão legítimo, sobrescreva só nesse vídeo com `--morph-close 0 --fill-holes 0` (`preview` e `run`).
   - Confira o novo `*_preview.png` gerado após a correção.

4. **Política de Purga (CRÍTICO):**
   - **Pasta de SAÍDA (`BGR_OUTPUT_DIR`):** **JAMAIS** apague arquivos da pasta de saída automaticamente. Os vídeos ficam lá acumulados até a usuária apagar manualmente ou pedir explicitamente uma limpeza/purga da saída (e confirme antes se houver dúvida).
   - **Pasta de ENTRADA (`BGR_INPUT_DIR`):** **SOMENTE APÓS** todos os vídeos terem sido salvos com sucesso na pasta de saída, validados visualmente e sem precisar de novas correções, execute:
     ```bash
     python bgremove.py purge-input
     ```
     *(Isso remove apenas os originais já validados, mantendo a pasta de entrada limpa para os próximos vídeos. Se a usuária passou um arquivo avulso fora de `BGR_INPUT_DIR`, não rode `purge-input` sem ela pedir.)*

5. **Resposta final (curta e objetiva em português):**
   - Liste os arquivos salvos na pasta de saída e seus tamanhos.
   - Informe tempo total e média por MB (`total_wall_sec` e `sec_per_mb`).
   - Diga se a pasta de entrada foi limpa após a validação e se precisou corrigir algum vídeo (qual e o motivo).
