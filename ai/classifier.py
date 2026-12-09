"""Modelo de Machine Learning: TF-IDF (palavras + caracteres) + Naive Bayes Complementar.

Entrada do modelo = nome do ficheiro + extensão + conteúdo extraído.
Saída = categoria + probabilidade (usada como confiança).

Milestone 3: os hiperparâmetros abaixo foram escolhidos com o script
avaliar_modelo.py (validação cruzada por subtipo de documento). Ver
o relatório da Milestone 3 para a justificação de cada valor.
"""
import os
import re

import joblib
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.naive_bayes import ComplementNB
from sklearn.pipeline import FeatureUnion, Pipeline

PASTA_MODELO = os.getenv("PASTA_MODELO", os.path.join(os.path.dirname(__file__), "modelo"))
CAMINHO_MODELO = os.path.join(PASTA_MODELO, "modelo.joblib")

# Hiperparâmetros escolhidos na Milestone 3 com avaliar_modelo.py (ver relatório)
PARAMS = {
    "algoritmo": "nb",   # Complement Naive Bayes: melhor F1 em subtipos não vistos e menos "Por rever"
    "alpha": 0.03,       # suavização do NB (regularização): 1-3 = underfitting; 0.01-0.1 equivalentes
    "rep_nome": 2,       # o nome entra 2x; testado com nomes genéricos, não cria dependência do nome
    "chars": True,       # n-gramas de caracteres (3-5): robustos a erros de OCR e palavras coladas
    "min_df": 1,
    "max_df": 0.5,       # ignora termos em mais de metade dos documentos (palavras sem informação)
    "C": 1.0,            # só usado se algoritmo = "logreg"
}
NOMES_ALGORITMO = {"nb": "TF-IDF + Naive Bayes", "logreg": "TF-IDF + regressão logística"}

def preparar_texto(nome: str, extensao: str, texto: str, rep_nome: int | None = None) -> str:
    """Junta o nome (separado em palavras), a extensão e o conteúdo num só texto."""
    if rep_nome is None:
        rep_nome = PARAMS["rep_nome"]
    palavras_nome = " ".join(re.split(r"[\s_\-.()\[\]]+", os.path.splitext(nome)[0]))
    marca_ext = f"ext_{extensao.lstrip('.')}" if extensao else "ext_nenhuma"
    return " ".join([palavras_nome] * rep_nome + [marca_ext] * rep_nome + [texto])


def novo_pipeline(algoritmo: str | None = None, **kw) -> Pipeline:
    p = {**PARAMS, **kw}
    algoritmo = algoritmo or p["algoritmo"]
    palavras = TfidfVectorizer(
        lowercase=True, strip_accents="unicode", ngram_range=(1, 2), sublinear_tf=True,
        min_df=p["min_df"], max_df=p["max_df"], max_features=50000,
    )
    if p["chars"]:
        caracteres = TfidfVectorizer(
            lowercase=True, strip_accents="unicode", analyzer="char_wb", ngram_range=(3, 5),
            sublinear_tf=True, min_df=p["min_df"], max_df=p["max_df"], max_features=80000,
        )
        features = FeatureUnion([("palavras", palavras), ("caracteres", caracteres)])
    else:
        features = palavras

    if algoritmo == "nb":
        clf = ComplementNB(alpha=p["alpha"])
    else:
        clf = LogisticRegression(max_iter=3000, C=p["C"], class_weight="balanced")
    return Pipeline([("tfidf", features), ("clf", clf)])


class Classificador:
    """Carrega o modelo do disco e recarrega-o sozinho quando é retreinado."""

    def __init__(self, caminho: str = CAMINHO_MODELO):
        self.caminho = caminho
        self._modelo = None
        self._mtime = None

    def _carregar_se_mudou(self):
        mtime = os.path.getmtime(self.caminho)
        if mtime != self._mtime:
            self._modelo = joblib.load(self.caminho)
            self._mtime = mtime

    def prever(self, info: dict) -> tuple[str, float]:
        self._carregar_se_mudou()
        x = preparar_texto(info["nome"], info["extensao"], info["texto"])
        probs = self._modelo.predict_proba([x])[0]
        i = probs.argmax()
        return self._modelo.classes_[i], float(probs[i])
