"""Avaliação com documentos REAIS de datasets públicos (Milestone 3, parte 2).

Compara dois modelos com os mesmos hiperparâmetros (classifier.PARAMS):
  A) treinado só com sementes + dataset gerado (o modelo da 1.ª parte da Milestone 3)
  B) igual, mais dataset/externo_treino.csv (documentos reais)

Os dois são testados em dataset/externo_teste.csv (documentos reais que NENHUM dos dois viu) com a
decisão completa do worker (regras + modelo + limiar 0,6), e nos testes sintéticos da 1.ª parte
(para confirmar que juntar dados reais não estragou o resto).

Uso:  python avaliar_externos.py      (precisa de dataset/externo_*.csv: ver dataset/importar_externos.py)
"""
import csv
import json
import os
import random
import warnings
from collections import Counter, defaultdict

import numpy as np

import avaliar_modelo as A
import worker
from classifier import novo_pipeline, preparar_texto, PARAMS
from extract import EXT_IMAGEM

warnings.filterwarnings("ignore")
AQUI = os.path.dirname(os.path.abspath(__file__))
FONTES = {"arxiv": "Artigos arXiv (EN)", "nlp_papers": "Artigos NLP completos (EN)",
          "faturas_pt": "Fotos de talões PT (OCR)"}


class ModeloEmMemoria:
    """Mesma interface que classifier.Classificador, mas com o pipeline já em memória."""

    def __init__(self, pipeline):
        self.p = pipeline

    def prever(self, info):
        probs = self.p.predict_proba([preparar_texto(info["nome"], info["extensao"], info["texto"])])[0]
        i = probs.argmax()
        return self.p.classes_[i], float(probs[i])


def ler_externo(nome):
    with open(os.path.join(A.DATASET, nome), encoding="utf-8") as f:
        return [(l["nome"], l["texto"], l["categoria"], l["fonte"]) for l in csv.DictReader(f, delimiter=";")]


def info_de(nome, texto):
    ext = os.path.splitext(nome)[1].lower()
    return {"nome": nome, "extensao": ext, "texto": texto, "exif": {}, "e_imagem": ext in EXT_IMAGEM}


def avaliar_pipeline_completo(modelo, itens, generico=False):
    r = random.Random(5)
    por_fonte = defaultdict(Counter)
    for nome, texto, cat, fonte in itens:
        if generico:
            nome = r.choice(A.GENERICOS) + os.path.splitext(nome)[1].lower()
        prevista, conf, _ = worker.decidir(info_de(nome, texto), modelo)
        c = por_fonte[fonte]
        c["total"] += 1
        if prevista == cat:
            c["certos"] += 1
        elif prevista == "Por rever":
            c["por_rever"] += 1
        else:
            c["errados"] += 1
            c[f"-> {prevista}"] += 1
    return {f: {"total": c["total"], "certos": c["certos"] / c["total"], "por_rever": c["por_rever"] / c["total"],
                "errados_sem_aviso": c["errados"] / c["total"],
                "para_onde": {k[3:]: v for k, v in c.items() if k.startswith("-> ")}}
            for f, c in por_fonte.items()}


def main():
    dev, teste_sub, indep = A.carregar()
    # A.carregar() já junta dataset/externo_treino.csv ao desenvolvimento: aqui separamos outra vez
    dev = [d for d in dev if not d[3].startswith("externo:")]
    ext_tr, ext_te = ler_externo("externo_treino.csv"), ler_externo("externo_teste.csv")
    print(f"externo: treino={len(ext_tr)} {dict(Counter(f for *_, f in ext_tr))} | "
          f"teste={len(ext_te)} {dict(Counter(f for *_, f in ext_te))}")

    rep = PARAMS["rep_nome"]
    modelos = {}
    for nome, itens in (("A_sem_reais", dev), ("B_com_reais", dev + ext_tr)):
        p = novo_pipeline(**PARAMS).fit(A.X_de(itens, rep=rep), A.y_de(itens))
        modelos[nome] = ModeloEmMemoria(p)

    res = {"tamanhos": {"externo_treino": dict(Counter(f for *_, f in ext_tr)),
                        "externo_teste": dict(Counter(f for *_, f in ext_te))}, "modelos": {}}
    for nome, m in modelos.items():
        r = {"externo": avaliar_pipeline_completo(m, ext_te),
             "externo_nome_generico": avaliar_pipeline_completo(m, ext_te, generico=True)}
        for conj, itens in (("subtipos_novos", teste_sub), ("independente", indep)):
            r[conj] = A.f1_texto(A.y_de(itens), m.p.predict(A.X_de(itens, rep=rep)))
        res["modelos"][nome] = r
        print(f"\n== {nome}")
        for f, v in r["externo"].items():
            print(f"  {FONTES[f]:30} certos {v['certos']:.0%}  por rever {v['por_rever']:.0%}  "
                  f"errados {v['errados_sem_aviso']:.0%}  {v['para_onde']}")
        print(f"  F1 subtipos novos {r['subtipos_novos']:.3f} | F1 independente {r['independente']:.3f}")

    os.makedirs(A.RELATORIO, exist_ok=True)
    with open(os.path.join(A.RELATORIO, "resultados_externos.json"), "w", encoding="utf-8") as f:
        json.dump(res, f, ensure_ascii=False, indent=1)
    grafico(res)
    print("\nResultados em relatorio/resultados_externos.json")


def grafico(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    fontes = list(res["modelos"]["A_sem_reais"]["externo"].keys())
    x = np.arange(len(fontes))
    fig, ax = plt.subplots(figsize=(7.2, 4))
    for i, (m, cor, rot) in enumerate((("A_sem_reais", "#8a8a8a", "Sem dados reais no treino"),
                                       ("B_com_reais", "#2a6fdb", "Com dados reais no treino"))):
        v = [res["modelos"][m]["externo"][f]["certos"] for f in fontes]
        ax.bar(x + (i - .5) * .4, v, .4, color=cor, label=rot)
        for xi, vi in zip(x, v):
            ax.text(xi + (i - .5) * .4, vi + .01, f"{vi:.1%}".replace(".", ","), ha="center", fontsize=8)
    ax.set_xticks(x, [FONTES[f] for f in fontes], fontsize=9)
    ax.set_ylim(0, 1.25); ax.set_ylabel("Classificados corretamente")
    ax.set_title("Documentos reais nunca vistos (regras + modelo + limiar)")
    ax.legend(frameon=False, loc="upper left", fontsize=8, ncol=2)
    fig.tight_layout(); fig.savefig(os.path.join(A.RELATORIO, "comparacao_externos.png"), dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
