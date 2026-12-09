"""Treino do classificador.

Fontes de exemplos:
  - dataset/sementes.csv      exemplos escritos à mão (Milestone 2)
  - dataset/gerado.csv        dataset v2 gerado por dataset/gerar_dataset.py (Milestone 3)
  - dataset/externo_treino.csv  documentos REAIS de datasets públicos (dataset/importar_externos.py)
  - dataset/<Categoria>/      ficheiros reais opcionais, um por exemplo
  - correções dos utilizadores no MongoDB (--correcoes), com peso maior

NÃO entram no treino: dataset/teste_independente.csv, dataset/externo_teste.csv e
dataset/teste_real/ (só avaliação).
Os hiperparâmetros estão em classifier.PARAMS e foram escolhidos com avaliar_modelo.py.
"""

import argparse
import csv
import os
import sys
import tempfile
from collections import Counter

import joblib

from classifier import CAMINHO_MODELO, novo_pipeline, preparar_texto
from extract import extrair

PASTA_DATASET = os.path.join(os.path.dirname(__file__), "dataset")
CATEGORIAS = ["Académico", "Fotografias", "Capturas de ecrã", "Código", "Faturas e finanças", "Documentos pessoais"]
PESO_CORRECAO = 3.0  # uma correção de um utilizador real vale mais que um exemplo sintético


def _ler_csv(nome_ficheiro):
    X, y = [], []
    caminho = os.path.join(PASTA_DATASET, nome_ficheiro)
    if not os.path.exists(caminho):
        return X, y
    with open(caminho, encoding="utf-8") as f:
        for linha in csv.DictReader(f, delimiter=";"):
            ext = os.path.splitext(linha["nome"])[1].lower()
            X.append(preparar_texto(linha["nome"], ext, linha["texto"] or ""))
            y.append(linha["categoria"])
    return X, y


def carregar_sementes():
    return _ler_csv("sementes.csv")


def carregar_gerado():
    return _ler_csv("gerado.csv")


def carregar_externo():
    return _ler_csv("externo_treino.csv")


def carregar_pastas():
    X, y = [], []
    for categoria in CATEGORIAS:
        pasta = os.path.join(PASTA_DATASET, categoria)
        if not os.path.isdir(pasta):
            continue
        for nome in os.listdir(pasta):
            caminho = os.path.join(pasta, nome)
            if os.path.isfile(caminho):
                with open(caminho, "rb") as f:
                    info = extrair(nome, None, f.read())
                X.append(preparar_texto(info["nome"], info["extensao"], info["texto"]))
                y.append(categoria)
    return X, y


def carregar_correcoes():
    """Usa a última correção de cada ficheiro (descarrega e decifra o ficheiro)."""
    import armazenamento
    from pymongo import MongoClient

    bd = MongoClient(os.environ["MONGO_URI"])[os.getenv("MONGO_BD", "bluegarden")]
    ultima = {}
    for c in bd.correcoes.find().sort("criado_em", 1):
        ultima[c["ficheiro_id"]] = c["categoria_nova"]

    X, y = [], []
    for fid, categoria in ultima.items():
        if categoria == "Por rever":
            continue
        f = bd.ficheiros.find_one({"_id": fid})
        if not f:
            continue
        try:
            info = extrair(f["nome"], f.get("tipo_mime"), armazenamento.ler(f["chave_minio"]))
        except Exception as e:
            print(f"  aviso: não consegui ler {f['nome']}: {e}")
            continue
        X.append(preparar_texto(info["nome"], info["extensao"], info["texto"]))
        y.append(categoria)
    return X, y


def treinar(com_correcoes=False, avaliar=False, algoritmo=None, destino=CAMINHO_MODELO):
    X, y, pesos = [], [], []
    fontes = {}
    for nome, carregar in (("sementes", carregar_sementes), ("gerado", carregar_gerado),
                           ("externo", carregar_externo), ("pastas", carregar_pastas)):
        Xi, yi = carregar()
        X += Xi; y += yi; pesos += [1.0] * len(Xi); fontes[nome] = len(Xi)
    if com_correcoes:
        Xc, yc = carregar_correcoes()
        X += Xc; y += yc; pesos += [PESO_CORRECAO] * len(Xc); fontes["correcoes"] = len(Xc)

    print(f"Exemplos: {len(X)} {fontes}")
    print("Por categoria:", dict(Counter(y)))

    modelo = novo_pipeline(algoritmo)

    if avaliar:
        # Avaliação rápida (aleatória). A avaliação a sério, por subtipo, está em avaliar_modelo.py
        from sklearn.model_selection import cross_val_predict, StratifiedKFold
        from sklearn.metrics import classification_report
        k = min(5, min(Counter(y).values()))
        if k >= 2:
            prev = cross_val_predict(modelo, X, y, cv=StratifiedKFold(k, shuffle=True, random_state=1))
            print(classification_report(y, prev, zero_division=0))

    modelo.fit(X, y, clf__sample_weight=pesos)
    os.makedirs(os.path.dirname(destino), exist_ok=True)
    # Gravar num ficheiro temporário e mudar o nome: o worker nunca lê um modelo a meio
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(destino), suffix=".tmp")
    os.close(fd)
    joblib.dump(modelo, tmp)
    os.replace(tmp, destino)
    print(f"Modelo gravado em {destino}")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--correcoes", action="store_true")
    p.add_argument("--avaliar", action="store_true")
    p.add_argument("--algoritmo", choices=["logreg", "nb"], default=os.getenv("ALGORITMO_IA"),
                   help="por omissão usa classifier.PARAMS['algoritmo']")
    a = p.parse_args()
    treinar(a.correcoes, a.avaliar, a.algoritmo)
    sys.exit(0)
