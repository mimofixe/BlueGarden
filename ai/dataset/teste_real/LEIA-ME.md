# Ficheiros reais para testar a IA

Esta pasta serve para testar a IA com **ficheiros verdadeiros** (os vossos, de colegas, da família...), e não com os exemplos gerados. É a prova de que o modelo aprendeu o padrão geral de cada categoria.

**Estes ficheiros nunca são usados para treinar.** O `train.py` não lê esta pasta, por isso o teste é justo.

## Como usar

1. Copiem cada ficheiro para a subpasta da **categoria certa**. O nome da pasta é a resposta correta:

   | Pasta | O que pôr lá |
   |---|---|
   | `Académico/` | slides, enunciados, testes, fichas, apontamentos, relatórios, trabalhos, artigos |
   | `Documentos pessoais/` | CV, cartas de motivação, contratos, certidões, declarações, certificados, seguros |
   | `Faturas e finanças/` | faturas, talões, recibos, extratos, IRS, comprovativos de pagamento, orçamentos |
   | `Código/` | ficheiros de código (`.py`, `.js`, `.java`, ...) |
   | `Fotografias/` | fotos tiradas com telemóvel ou câmara |
   | `Capturas de ecrã/` | screenshots |

2. **Só da primeira vez**, instalem as dependências no ambiente virtual da pasta `ai` (no Windows):

   ```powershell
   cd ai
   .venv\Scripts\activate
   python -m pip install -r requirements-local.txt
   ```

   Usem o `requirements-local.txt` e não o `requirements.txt`: este último fixa versões para o Docker (Python 3.12) que não existem para Python 3.14.

3. Corram, dentro da pasta `ai` (com o ambiente ativo):

   ```bash
   python testar_reais.py                  # resultado ficheiro a ficheiro
   python testar_reais.py --nome-generico  # o mesmo, mas com os nomes trocados por "documento.pdf"
   python avaliar_modelo.py                # (opcional) inclui os reais no relatório completo
   ```

   O `testar_reais.py` usa exatamente a mesma decisão que o worker (regras + modelo + limiar de 0,6) e grava a tabela em `relatorio/teste_real.csv`.

## Dicas para um bom teste

- **Quantidade:** o ideal são pelo menos **10 a 20 ficheiros por categoria de texto** (Académico, Documentos pessoais, Faturas e finanças). Com 2 ou 3, o resultado diz pouco.
- **Variedade:** misturem tipos diferentes dentro da mesma categoria (ex.: em Faturas, não ponham só faturas da EDP).
- **Deixem os nomes como estão:** `Documento1.docx` ou `scan0003.pdf` são exatamente o que o modelo tem de aguentar. Não mudem os nomes para os tornar "mais fáceis".
- **Formatos que a IA lê:** PDF com texto, DOCX, TXT, MD, CSV, código e imagens (com OCR se o Tesseract estiver instalado). PDFs digitalizados sem texto só são avaliados pelo nome. O script avisa quando isso acontece.
- **Ficheiros que não cabem em nenhuma categoria** (ex.: um bilhete de cinema) não devem ser postos aqui, porque não têm resposta certa.

## Privacidade

O conteúdo destas pastas está no `.gitignore` e **não vai para o GitHub**. Só vão o `LEIA-ME.md` e os `.gitkeep` que mantêm as pastas. Mesmo assim, evitem documentos de outras pessoas sem autorização. O `relatorio/teste_real*.csv` (que tem os nomes dos ficheiros) também fica fora do git.

## Se um ficheiro falhar

O ficheiro errado **não** deve ser copiado para o treino só para "passar no teste", porque assim o teste deixa de ser justo. Se quiserem ensinar o modelo com ficheiros reais, ponham **outros** ficheiros parecidos em `ai/dataset/<Categoria>/` (o `train.py` já lê essas pastas) e mantenham os de teste aqui. Na aplicação, a forma normal é corrigir a categoria: as correções entram no retreino com `--correcoes`.
