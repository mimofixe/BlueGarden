"""Estado da arquitetura, para a página "Arquitetura" das definições.

Esta instância do backend verifica, em paralelo e com timeouts curtos, cada
componente do sistema e diz quem é ela própria (a instância a que o
utilizador está ligado). A página pergunta isto a cada 2 s: quando um
servidor cai e o Nginx passa o utilizador para outro, a resposta passa a
vir de outra instância e a página mostra a mudança.
"""
import logging
import os
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from functools import lru_cache

from bson import ObjectId
from fastapi import APIRouter, Depends
from pymongo import MongoClient, ReadPreference

from auth import utilizador_atual
from db import MONGO_URI, NOME_BD

router = APIRouter(prefix="/api/sistema", tags=["sistema"])
log = logging.getLogger("bluegarden")

INSTANCIA = os.getenv("INSTANCIA", "local")
TIMEOUT = 1.0  # segundos por verificação

FRONTENDS = os.getenv("SISTEMA_FRONTENDS", "frontend1,frontend2").split(",")
BACKENDS = os.getenv("SISTEMA_BACKENDS", "backend1,backend2,backend3").split(",")
MINIOS = [e.split(":")[0] for e in os.getenv("MINIO_ENDPOINTS", "minio1:9000").split(",")]
MINIO_PORTA = os.getenv("MINIO_ENDPOINTS", "minio1:9000").split(",")[0].split(":")[-1]
WORKERS = os.getenv("SISTEMA_WORKERS", "ai-worker1,ai-worker2").split(",")
WORKER_VIVO = timedelta(seconds=15)  # sem sinal de vida há mais do que isto = em baixo


@lru_cache
def _mongo() -> MongoClient:
    # Cliente próprio com timeouts curtos: com a BD em baixo a página não pode
    # ficar 15 s à espera (o cliente normal espera por uma eleição)
    return MongoClient(MONGO_URI, serverSelectionTimeoutMS=1500, connectTimeoutMS=1000,
                       socketTimeoutMS=1500)


def _http_ok(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT) as r:
            return 200 <= r.status < 300
    except Exception:
        return False


def _no(nome: str, ok: bool, detalhe: str = "") -> dict:
    return {"nome": nome, "estado": "ok" if ok else "em_baixo", "detalhe": detalhe}


def _mongo_nos() -> list[dict]:
    nomes = [h.split(":")[0] for h in MONGO_URI.split("//")[1].split("/")[0].split(",")]
    try:
        r = _mongo().admin.command("replSetGetStatus", read_preference=ReadPreference.NEAREST)
    except Exception:
        return [_no(n, False, "sem resposta") for n in nomes]
    por_nome = {m["name"].split(":")[0]: m for m in r.get("members", [])}
    nos = []
    for n in nomes:
        m = por_nome.get(n)
        if not m or not m.get("health"):
            nos.append(_no(n, False, "sem resposta"))
        else:
            papel = {"PRIMARY": "primário", "SECONDARY": "secundário"}.get(m["stateStr"], m["stateStr"].lower())
            nos.append(_no(n, True, papel))
    return nos


def _workers() -> list[dict]:
    try:
        # NEAREST: lê de qualquer nó vivo, mesmo durante uma eleição do MongoDB
        sinais = _mongo()[NOME_BD]["workers_ia"].with_options(read_preference=ReadPreference.NEAREST)
        docs = {d["_id"]: d for d in sinais.find({})}
    except Exception as e:
        log.warning("Não foi possível ler os sinais de vida dos workers: %s", e)
        return [{"nome": w, "estado": "desconhecido", "detalhe": "BD indisponível"} for w in WORKERS]
    agora = datetime.now(timezone.utc)
    res = []
    for w in WORKERS:
        d = docs.get(w)
        visto = d["visto_em"].replace(tzinfo=timezone.utc) if d else None
        if not visto or agora - visto > WORKER_VIVO:
            res.append(_no(w, False, "sem sinal de vida"))
        else:
            res.append(_no(w, True, f"a analisar {d['a_analisar']}" if d.get("a_analisar") else "à espera"))
    return res


@router.get("/estado")
def estado(_: ObjectId = Depends(utilizador_atual)):
    with ThreadPoolExecutor(max_workers=16) as ex:
        f_front = {n: ex.submit(_http_ok, f"http://{n}/saude-frontend") for n in FRONTENDS}
        f_back = {n: ex.submit(_http_ok, f"http://{n}:8000/api/saude") for n in BACKENDS if n != INSTANCIA}
        f_minio = {n: ex.submit(_http_ok, f"http://{n}:{MINIO_PORTA}/minio/health/live") for n in MINIOS}
        f_mongo = ex.submit(_mongo_nos)
        f_workers = ex.submit(_workers)

        backends = [_no(n, True) if n == INSTANCIA else _no(n, f_back[n].result())
                    for n in BACKENDS]
        return {
            "instancia": INSTANCIA,
            "verificado_em": datetime.now(timezone.utc).isoformat(),
            "componentes": {
                "nginx": [_no("nginx", True, "balanceador de carga")],
                "frontends": [_no(n, f.result()) for n, f in f_front.items()],
                "backends": backends,
                "mongo": f_mongo.result(),
                "minio": [_no(n, f.result()) for n, f in f_minio.items()],
                "workers": f_workers.result(),
            },
        }
