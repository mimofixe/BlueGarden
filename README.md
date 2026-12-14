<div align="center">

# ❀ Blue Garden

**Repositório de ficheiros distribuído on-line, com organização automática por Inteligência Artificial**

![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?logo=fastapi&logoColor=white)
![MongoDB](https://img.shields.io/badge/MongoDB-7-47A248?logo=mongodb&logoColor=white)
![MinIO](https://img.shields.io/badge/MinIO-distribu%C3%ADdo-C72E49?logo=minio&logoColor=white)
![Docker](https://img.shields.io/badge/Docker_Compose-2496ED?logo=docker&logoColor=white)
![scikit-learn](https://img.shields.io/badge/scikit--learn-F7931E?logo=scikitlearn&logoColor=white)

Projeto de Desenvolvimento de Software · L-EI · IADE – Universidade Europeia · 2026/2027

</div>

---

## Índice

- [Sobre o projeto](#sobre-o-projeto)
- [Funcionalidades](#funcionalidades)
- [Arquitetura](#arquitetura)
- [Como correr](#como-correr)
- [Demonstração de tolerância a faltas](#demonstração-de-tolerância-a-faltas)
- [Inteligência Artificial](#inteligência-artificial)
- [Estrutura do código](#estrutura-do-código)
- [Equipa](#equipa)

---

## Sobre o projeto

O **Blue Garden** é um repositório de ficheiros on-line, semelhante ao Google Drive, que guarda os ficheiros de forma **distribuída e tolerante a faltas** e os **organiza automaticamente por categoria** com IA.

O utilizador carrega os ficheiros e encontra-os já arrumados. Quando a IA não tem certeza suficiente, o ficheiro vai para **Por rever**, e cada correção do utilizador serve para treinar o modelo outra vez.

## Funcionalidades

| | |
|---|---|
| **Contas** | Registo e login com passwords bcrypt e sessões JWT |
| **Ficheiros** | Upload de ficheiros ou de pastas inteiras (mantém as subpastas) com progresso por ficheiro, download, pastas, pesquisa por nome, ordenação por nome/data/tamanho |
| **Pré-visualização** | Imagens, PDF, vídeo, áudio e texto abrem no browser (duplo clique ou Enter); miniaturas das imagens nos cartões |
| **Seleção múltipla** | Ctrl/Shift+clique, Ctrl+A: mover, mudar a categoria ou enviar para a reciclagem vários ficheiros de uma vez |
| **Armazenamento** | Espaço usado na barra lateral; limite por conta (`QUOTA_MB` no `.env`, 5 GB por omissão, inclui a reciclagem) |
| **Cifragem** | Ficheiros cifrados com Fernet no backend antes de chegarem ao armazenamento |
| **Categorização automática** | Académico · Fotografias · Capturas de ecrã · Código · Faturas e finanças · Documentos pessoais · Por rever |
| **Correções** | O utilizador corrige a categoria e a correção fica guardada para retreino |
| **Reciclagem** | Apagar, restaurar ou eliminar definitivamente |
| **Perfil** | Foto de perfil (cifrada como os ficheiros) e modo escuro, guardados na conta |
| **Definições da IA** | Ligar/desligar a categorização automática e escolher a confiança mínima (abaixo dela o ficheiro vai para *Por rever*) |
| **Arquitetura ao vivo** | Página nas definições com o estado de cada contentor e o frontend/backend a que estás ligado; mostra a mudança quando um servidor cai |
| **Tolerância a faltas** | O sistema continua a funcionar com frontends, backends, workers de IA, nós da BD ou nós de armazenamento em baixo |

## Arquitetura

```mermaid
flowchart TB
    U([Browser]) -- HTTPS --> N[Nginx<br/>balanceador de carga]
    N --> F1[frontend1<br/>estático]
    N --> F2[frontend2<br/>estático]
    N --> B1[backend1<br/>FastAPI]
    N --> B2[backend2<br/>FastAPI]
    N --> B3[backend3<br/>FastAPI]

    subgraph BD [MongoDB · replica set rs0]
        M1[(mongo1)] --- M2[(mongo2)] --- M3[(mongo3)]
    end
    subgraph ARM [MinIO · erasure coding]
        S1[(minio1)] --- S2[(minio2)] --- S3[(minio3)] --- S4[(minio4)]
    end

    B1 & B2 & B3 --> BD
    B1 & B2 & B3 -- ficheiros cifrados --> ARM
    W1[ai-worker1<br/>scikit-learn] & W2[ai-worker2<br/>scikit-learn] -- fila de ficheiros pendentes --> BD
    W1 & W2 -- lê ficheiros --> ARM
```

| Componente | Réplicas | Falhas suportadas | Como se deteta e recupera |
|---|:---:|---|---|
| Frontend (estático) | 2 | 1 | O Nginx marca a instância como falhada e repete o pedido na outra |
| Backend (FastAPI) | 3 | até 2 | O Nginx marca a instância como falhada e repete o pedido noutra |
| MongoDB | 3 | 1 | Heartbeats do replica set e eleição automática de novo primário |
| MinIO | 4 | 1 na escrita, 2 na leitura | Erasure coding; o backend tenta o nó seguinte |
| Worker de IA | 2 | 1 (com os 2 em baixo, os uploads continuam e os ficheiros ficam em fila) | O outro worker continua a tirar ficheiros da fila; um ficheiro que fique preso em análise volta à fila ao fim de 5 min |
| Nginx | 1 | — | Único ponto de falha assumido (trabalho futuro: 2 Nginx + keepalived) |

**Afinidade de ligação:** cada browser guarda um identificador aleatório no cookie `bg_ligacao` e o Nginx usa o hash desse valor para o mandar sempre para o mesmo frontend e o mesmo backend. Só muda de servidor quando o seu cai (e volta quando ele recupera). Pedidos sem cookie, como os da demo, continuam espalhados por todas as instâncias. A página **Definições → Arquitetura** mostra isto em tempo real.

O modelo de faltas considera apenas **falhas por paragem** (*crash faults*); falhas bizantinas estão fora do âmbito.

## Como correr

### Requisitos

- [Docker Desktop](https://docs.docker.com/desktop/) (Windows/macOS) ou Docker Engine + Compose (Linux)
- [Git](https://git-scm.com/)
- 8 GB de RAM recomendados (o sistema arranca 15 contentores)
- No Windows, correr os scripts `.sh` no **Git Bash**

### Arranque

```bash
git clone https://github.com/mimofixe/BlueGarden.git
cd BlueGarden
git switch codigo

./scripts/gerar_env.sh          # cria o .env com segredos e o certificado HTTPS
docker compose up -d --build    # a primeira vez demora alguns minutos
docker compose ps               # todos os serviços devem estar "running"
```

Depois, abrir **https://localhost**, aceitar o aviso do certificado autoassinado e criar uma conta.

| Endereço | Para quê |
|---|---|
| https://localhost | Aplicação |
| https://localhost/api/docs | Documentação interativa da API |
| https://localhost/api/saude/detalhe | Estado do MongoDB e do MinIO vistos por um backend |
| http://localhost:9001 | Consola do MinIO (credenciais no `.env`) |

### Comandos úteis

```bash
docker compose logs -f backend1                       # ver logs em tempo real
docker compose up -d --build backend1 backend2 backend3   # aplicar alterações ao backend
docker compose stop                                   # parar tudo (os dados ficam)
docker compose down -v                                # apagar tudo, incluindo os dados
```

> [!NOTE]
> A MinIO deixou de publicar imagens Docker oficiais em 2026. Usamos `cgr.dev/chainguard/minio`, que é a mesma MinIO compilada a partir do código-fonte oficial.

## Demonstração de tolerância a faltas

```bash
./demo/demo_falhas.sh            # todos os cenários
./demo/demo_falhas.sh mongo      # só um: frontend | backend | mongo | minio | minio2 | ia
```

| Cenário | O que acontece | Resultado esperado |
|---|---|---|
| `frontend` | Para o `frontend1` | A página continua a abrir, servida pelo `frontend2` |
| `backend` | Para o `backend2` | Os pedidos passam para os outros 2 backends |
| `mongo` | Para o primário do MongoDB | Novo primário eleito em ~10 s; uploads continuam |
| `minio` | Para 1 nó MinIO | Leitura e escrita continuam |
| `minio2` | Para 2 nós MinIO | Leitura continua; escrita é recusada sem perda de dados |
| `ia` | Para o `ai-worker1` e depois os 2 workers | Com 1 worker, os ficheiros continuam a ser categorizados; com os 2 em baixo, ficam em fila até um voltar |

## Inteligência Artificial

Cada ficheiro passa por três etapas:

1. **Extração**: texto de PDF, DOCX, TXT e código; EXIF, dimensões e OCR (Tesseract) nas imagens.
2. **Regras**: tratam os casos óbvios (extensão de código, EXIF de câmara, nome de captura de ecrã, indicadores de fatura).
3. **Modelo**: **TF-IDF (palavras + caracteres) + Complement Naive Bayes** sobre o nome, a extensão e o conteúdo. Treinado com as sementes e com um dataset gerado de 1950 exemplos em 51 subtipos de documento; escolhido por validação cruzada por subtipo (relatório completo na release da Milestone 3; para o gerar outra vez: `python avaliar_modelo.py`).

Se a confiança for **inferior a 60%** (valor por omissão; cada utilizador pode mudá-lo em **Definições → Inteligência artificial**), o ficheiro vai para **Por rever**. Com a IA desligada, os ficheiros novos ficam com estado `SEM_IA` e a categoria é escolhida à mão; ao voltar a ligar, entram todos na fila.

As correções dos utilizadores ficam guardadas na coleção `correcoes`. Para retreinar:

```bash
docker compose exec ai-worker1 python train.py --correcoes --avaliar
```

Os 2 workers partilham o mesmo modelo (volume `ai-modelo`) e passam a usá-lo sem ser reiniciados. Cada correção pesa 3× mais que um exemplo sintético. Para comparar com a Regressão Logística: `--algoritmo logreg`. Para repetir a seleção do modelo e os gráficos: `python avaliar_modelo.py`.

## Estrutura do código

```
.
├── backend/           API FastAPI (autenticação, ficheiros, pastas, reciclagem)
├── ai/                Worker de IA (extração, regras, modelo, treino, dataset)
├── frontend/          Interface web (HTML, CSS e JavaScript, sem frameworks), servida por 2 instâncias
├── nginx/             Balanceador de carga e HTTPS (nginx.conf) e Nginx dos frontends (frontend.conf)
├── mongo/             Script de arranque do replica set
├── demo/              Script de demonstração das falhas
├── scripts/           Utilitários (gerar .env e certificados)
└── docker-compose.yml Definição de todos os serviços
```

## Segurança

- O `.env` (segredos) e `nginx/certs/` **nunca** vão para o Git (ver `.gitignore`).
- A `FERNET_CHAVE` do `.env` decifra todos os ficheiros: **se se perder, os ficheiros ficam ilegíveis**. Partilhar só por mensagem privada dentro do grupo.

## Equipa

**Grupo 3**

| Nome |
|---|
| Francisco Lourinho |
| David Bação |
| Lucas Nicolau |

Docente: Rui Pascoal
