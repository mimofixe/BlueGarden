# Documentação técnica

## Arquitetura do sistema

- Arquitetura distribuída: `02_Imagens/img_05.jpg`
- Modelo de faltas: `02_Imagens/img_06.jpg`

## Diagramas UML

- Casos de uso: `02_Imagens/img_04.jpg`
- Classes: `02_Imagens/img_07.jpg`
- Sequência (carregar um ficheiro): `02_Imagens/img_08.jpg`

## Capturas da aplicação

`02_Imagens/img_09.png` a `02_Imagens/img_18.png`

## Repositório Git

https://github.com/mimofixe/BlueGarden

- Ramo `codigo`: o protótipo (backend, frontend, IA, Docker Compose e script de testes de falha).
- Ramo `main`: este arquivo.

O relatório e a memória descritiva da 1.ª entrega estão em `1ª Entrega/`. O relatório e a apresentação da 2.ª entrega estão em `2ª Entrega/`. Os da 3.ª entrega estão em `3ª Entrega/`.

## Estrutura da base de dados

Base de dados `bluegarden` no MongoDB (replica set `rs0`, 3 nós). Os ficheiros em si não ficam aqui: ficam cifrados no MinIO, e o MongoDB guarda só a chave (`chave_minio`).

### Coleção `utilizadores`

| Campo | Tipo | Notas |
| --- | --- | --- |
| `_id` | ObjectId | |
| `nome` | String | |
| `email` | String | índice único |
| `password_hash` | String | bcrypt, nunca a password |
| `papel` | String | `utilizador` |
| `criado_em` | Date | |
| `pastas` | String[] | pastas vazias criadas pelo utilizador (ex.: `/Universidade`) |
| `tema` | String | `claro` ou `escuro` |
| `ia_ativa` | bool | `false` = os ficheiros novos não passam pela IA |
| `ia_limiar` | int | confiança mínima em %, 60 por omissão |
| `foto` | Objeto | `tipo`, `tamanho`, `atualizada_em`; a imagem fica cifrada no MinIO |

### Coleção `ficheiros`

Também funciona como fila do worker de IA (campo `estado`).

| Campo | Tipo | Notas |
| --- | --- | --- |
| `_id` | ObjectId | |
| `utilizador_id` | ObjectId | dono; todas as consultas filtram por este campo |
| `nome` | String | |
| `tamanho` | int | bytes |
| `tipo_mime` | String | |
| `pasta` | String | caminho, ex.: `/Universidade/Sistemas Distribuídos` (as pastas não são uma coleção) |
| `chave_minio` | String | `<utilizador_id>/<uuid>` |
| `estado` | String | `PENDENTE`, `EM_ANALISE`, `CATEGORIZADO` ou `SEM_IA` (IA desligada pelo utilizador) |
| `categoria` | String | uma das 7 categorias, ou vazio enquanto está na fila |
| `confianca` | float | 0 a 1 (1,0 quando o utilizador corrige) |
| `motivo_ia` | String | regra ou modelo que decidiu |
| `tentativas` | int | tentativas de análise (máximo 3) |
| `analisado_por` | String | worker que está a analisar o ficheiro |
| `em_analise_desde` | Date | para devolver à fila se o worker cair |
| `categorizado_em` | Date | |
| `corrigido` | bool | `true` depois de uma correção; o worker deixa de mexer no ficheiro |
| `apagado` | bool | `true` = está na reciclagem |
| `apagado_em` | Date | |
| `criado_em` | Date | |

Índices: (`utilizador_id`, `apagado`, `pasta`) e (`estado`, `criado_em`).

### Coleção `correcoes`

Cada correção feita pelo utilizador. Serve para voltar a treinar o modelo (`train.py --correcoes`).

| Campo | Tipo | Notas |
| --- | --- | --- |
| `_id` | ObjectId | |
| `utilizador_id` | ObjectId | |
| `ficheiro_id` | ObjectId | índice |
| `categoria_anterior` | String | o que a IA tinha decidido |
| `categoria_nova` | String | o que o utilizador escolheu |
| `criado_em` | Date | |

### Coleção `workers_ia`

Sinal de vida dos dois workers de IA, usado pela página Arquitetura.

| Campo | Tipo | Notas |
| --- | --- | --- |
| `_id` | String | nome do worker (`ai-worker1` ou `ai-worker2`) |
| `visto_em` | Date | atualizado a cada 5 segundos |
| `a_analisar` | String | ficheiro em análise, se houver |

### Garantias

- As escritas usam `w: majority`: só são confirmadas quando 2 dos 3 nós as têm.
- O upload grava primeiro no MinIO e só depois no MongoDB, para nunca haver metadados a apontar para um ficheiro que não existe.
- A passagem de `PENDENTE` para `EM_ANALISE` é atómica (`find_one_and_update`), por isso cada ficheiro só é analisado por um worker.
