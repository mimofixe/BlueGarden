"""Worker de IA: categoriza os ficheiros com estado PENDENTE.

Correm 2 instâncias iguais (ai-worker1 e ai-worker2) sobre a mesma fila.
Cada ficheiro é reservado com find_one_and_update (atómico no MongoDB), por
isso só um worker o analisa. O campo "analisado_por" guarda quem o reservou:
se um worker ficar preso e o ficheiro passar para o outro, o primeiro já não
consegue gravar o resultado por cima.

A confiança mínima é a de cada utilizador (definições > IA); se ele não a
tiver mudado, usa-se LIMIAR_CONFIANCA. A cada 5 s o worker grava um sinal de
vida na coleção "workers_ia", que a página "Arquitetura" usa para o mostrar.
"""

import logging
import os
import socket
import threading
import time
from datetime import datetime, timedelta, timezone

from pymongo import MongoClient, ReturnDocument

import armazenamento
import rules
from classifier import CAMINHO_MODELO, NOMES_ALGORITMO, PARAMS, Classificador
from extract import extrair

logging.basicConfig(level=logging.INFO,
                    format=f"[{os.getenv('INSTANCIA') or 'ia'}] %(levelname)s %(message)s")
log = logging.getLogger("ia")

LIMIAR = float(os.getenv("LIMIAR_CONFIANCA", "0.6"))  # por omissão, se o utilizador não mudou
TEMPO_MAX_ANALISE = timedelta(minutes=5)
MAX_TENTATIVAS = 3
INSTANCIA = os.getenv("INSTANCIA") or socket.gethostname()
INTERVALO_SINAL = 5  # segundos entre sinais de vida
a_analisar = None    # nome do ficheiro em análise (aparece na página "Arquitetura")


def agora():
    return datetime.now(timezone.utc)


def colecao():
    c = MongoClient(os.environ["MONGO_URI"], serverSelectionTimeoutMS=15000, w="majority")
    return c[os.getenv("MONGO_BD", "bluegarden")]["ficheiros"]


def decidir(info: dict, modelo: Classificador, limiar: float = LIMIAR) -> tuple[str, float, str]:
    """Combina regras e modelo. Devolve (categoria, confiança, motivo).

    limiar: confiança mínima (0 a 1); abaixo dela o ficheiro vai para "Por rever".
    """
    regra = rules.aplicar(info)
    if regra and regra[1] >= 0.9:
        escolha = regra  # regra forte ganha ao modelo
    else:
        categoria, conf = modelo.prever(info)
        escolha = (categoria, conf, f"modelo {NOMES_ALGORITMO[PARAMS['algoritmo']]}")

        if regra and regra[1] > conf:
            escolha = regra
        elif not regra and conf < limiar:
            recurso = rules.recurso_imagem(info)
            if recurso and recurso[1] > conf:
                escolha = recurso

    # O limiar do utilizador aplica-se a tudo, também às regras fortes
    if escolha[1] < limiar:
        return "Por rever", escolha[1], f"confiança baixa (palpite: {escolha[0]})"
    return escolha


def limiar_do_utilizador(ficheiros, uid) -> float:
    u = ficheiros.database["utilizadores"].find_one({"_id": uid}, {"ia_limiar": 1}) or {}
    if u.get("ia_limiar") is None:
        return LIMIAR
    return u["ia_limiar"] / 100


def sinal_de_vida():
    """Corre numa thread à parte: assim o sinal continua mesmo durante um OCR demorado."""
    sinais = None
    falhou_antes = False
    while True:
        try:
            if sinais is None:
                sinais = colecao().database["workers_ia"]
            sinais.update_one(
                {"_id": INSTANCIA},
                {"$set": {"visto_em": agora(), "a_analisar": a_analisar}},
                upsert=True,
            )
            if falhou_antes:
                log.info("Sinal de vida recuperado")
            falhou_antes = False
        except Exception as e:
            # BD em eleição: tenta na próxima (avisa só uma vez por falha seguida)
            if not falhou_antes:
                log.warning("Sinal de vida falhou: %s", e)
            falhou_antes = True
        time.sleep(INTERVALO_SINAL)


def recuperar_presos(ficheiros):
    limite = agora() - TEMPO_MAX_ANALISE
    r = ficheiros.update_many(
        {"estado": "EM_ANALISE", "em_analise_desde": {"$lt": limite}},
        {"$set": {"estado": "PENDENTE"}, "$unset": {"analisado_por": ""}},
    )
    if r.modified_count:
        log.warning("%d ficheiro(s) presos em EM_ANALISE voltaram para a fila", r.modified_count)


def proximo(ficheiros):
    return ficheiros.find_one_and_update(
        {"estado": "PENDENTE", "apagado": False, "corrigido": {"$ne": True}},
        {"$set": {"estado": "EM_ANALISE", "em_analise_desde": agora(), "analisado_por": INSTANCIA},
         "$inc": {"tentativas": 1}},
        sort=[("criado_em", 1)],
        return_document=ReturnDocument.AFTER,
    )


def processar(ficheiros, f, modelo):
    dados = armazenamento.ler(f["chave_minio"])
    info = extrair(f["nome"], f.get("tipo_mime"), dados)
    limiar = limiar_do_utilizador(ficheiros, f.get("utilizador_id"))
    categoria, conf, motivo = decidir(info, modelo, limiar)
    # Só grava se o ficheiro ainda for deste worker e o utilizador não o tiver corrigido
    r = ficheiros.update_one(
        {"_id": f["_id"], "estado": "EM_ANALISE", "analisado_por": INSTANCIA,
         "corrigido": {"$ne": True}},
        {"$set": {
            "estado": "CATEGORIZADO",
            "categoria": categoria,
            "confianca": round(conf, 3),
            "motivo_ia": motivo,
            "categorizado_em": agora(),
        }, "$unset": {"em_analise_desde": "", "analisado_por": ""}},
    )
    if not r.modified_count:
        log.info("%s já não é deste worker (corrigido ou passado a outro); resultado ignorado",
                 f["nome"])
        return
    log.info("%s -> %s (%.2f) [%s]", f["nome"], categoria, conf, motivo)


def falhou(ficheiros, f, erro):
    if f.get("tentativas", 1) >= MAX_TENTATIVAS:
        alteracao = {"estado": "CATEGORIZADO", "categoria": "Por rever", "confianca": 0.0,
                     "motivo_ia": f"erro na análise: {erro}"[:300]}
    else:
        alteracao = {"estado": "PENDENTE"}
    ficheiros.update_one(
        {"_id": f["_id"], "estado": "EM_ANALISE", "analisado_por": INSTANCIA},
        {"$set": alteracao, "$unset": {"analisado_por": "", "em_analise_desde": ""}},
    )


def main():
    global a_analisar
    threading.Thread(target=sinal_de_vida, daemon=True).start()

    if not os.path.exists(CAMINHO_MODELO):
        # Se os 2 workers arrancarem ao mesmo tempo, ambos treinam; não há problema
        # porque o train.py grava num temporário e troca o ficheiro de forma atómica.
        log.info("Ainda não há modelo, a treinar com o dataset inicial")
        from train import treinar
        treinar()

    modelo = Classificador()
    ficheiros = None
    ultima_recuperacao = 0.0

    while True:
        try:
            if ficheiros is None:
                ficheiros = colecao()
                log.info("%s ligado ao MongoDB; à espera de ficheiros PENDENTE", INSTANCIA)
            if time.time() - ultima_recuperacao > 30:
                recuperar_presos(ficheiros)
                ultima_recuperacao = time.time()

            f = proximo(ficheiros)
            if not f:
                time.sleep(2)
                continue
            a_analisar = f.get("nome")
            try:
                processar(ficheiros, f, modelo)
            except Exception as e:
                log.error("Falha a analisar %s: %s", f.get("nome"), e)
                falhou(ficheiros, f, e)
            finally:
                a_analisar = None
        except Exception as e:
            # MongoDB em eleição / rede: espera e tenta outra vez
            log.warning("Sem ligação às dependências: %s", e)
            time.sleep(3)


if __name__ == "__main__":
    main()
