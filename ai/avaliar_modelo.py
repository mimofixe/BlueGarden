"""Experiências de seleção e avaliação do modelo (Milestone 3).

Responde a três perguntas, com números e gráficos em relatorio/:
  1. O modelo aprende o padrão GERAL ou só o nosso "molde" de ficheiros?
     -> validação cruzada por SUBTIPO (GroupKFold): o fold de validação só tem tipos
        de documento que o modelo nunca viu; teste com nomes genéricos; teste só com nome.
  2. Está em underfitting ou overfitting?
     -> curva de validação (C) e curva de aprendizagem (tamanho do treino).
  3. A confiança é de fiar para o limiar de 0.6 ("Por rever")?
     -> cobertura e exatidão acima do limiar, calibração.

Uso:  python avaliar_modelo.py            (demora alguns minutos)
      python avaliar_modelo.py --rapido   (grelha mais pequena)
"""
import argparse
import csv
import glob
import json
import os
import random
import re
import warnings
from collections import Counter

import numpy as np
from joblib import Parallel, delayed
from sklearn.metrics import accuracy_score, confusion_matrix, f1_score, log_loss
from sklearn.model_selection import GroupKFold

from classifier import novo_pipeline, preparar_texto

warnings.filterwarnings("ignore")
AQUI = os.path.dirname(os.path.abspath(__file__))
DATASET = os.path.join(AQUI, "dataset")
RELATORIO = os.path.join(AQUI, "relatorio")
TEXTO = ["Académico", "Documentos pessoais", "Faturas e finanças"]  # categorias sem regras fortes
LIMIAR = 0.6
CUSTO_SILENCIOSO = 3.0  # um erro silencioso custa ao utilizador ~3x um ficheiro em "Por rever"

# Subtipos que ficam TOTALMENTE de fora até ao teste final (3 por categoria)
SUBTIPOS_TESTE = {"relatorio_lab", "programa_uc", "paper_en",
                  "certidao_nascimento", "carta_recomendacao", "lease_en",
                  "recibo_vencimento", "propinas_recibo", "receipt_en"}

GENERICOS = ["documento", "Documento1", "scan0001", "download (2)", "ficheiro", "untitled",
             "anexo", "CamScanner 01-01-2026", "doc", "temp", "a1b2c3d4e5", "IMG_1234_scan"]


# ------------------------------------------------------------------ dados
def ler_csv(caminho):
    with open(caminho, encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter=";"))


def ext(nome):
    return os.path.splitext(nome)[1].lower()


def grupo_semente(linha):
    """As sementes não têm subtipo: agrupamos pela 1.ª palavra do nome (ex.: 'CV', 'fatura')."""
    stem = re.split(r"[\s_\-.()]+", os.path.splitext(linha["nome"])[0].lower())[0]
    return f"semente:{linha['categoria']}:{re.sub(r'[0-9]+', '', stem)}"


def carregar():
    sementes = ler_csv(os.path.join(DATASET, "sementes.csv"))
    gerado = ler_csv(os.path.join(DATASET, "gerado.csv"))
    dev, teste_sub = [], []
    for l in sementes:
        dev.append((l["nome"], l["texto"] or "", l["categoria"], grupo_semente(l)))
    for l in gerado:
        item = (l["nome"], l["texto"], l["categoria"], l["subtipo"])
        (teste_sub if l["subtipo"] in SUBTIPOS_TESTE else dev).append(item)
    indep = [(l["nome"], l["texto"].replace("\\n", "\n"), l["categoria"], "indep")
             for l in ler_csv(os.path.join(DATASET, "teste_independente.csv"))]
    # Documentos reais de datasets públicos (dataset/importar_externos.py): a parte de treino entra
    # no desenvolvimento como no train.py (um grupo por fonte), a de teste fica para o fim
    caminho = os.path.join(DATASET, "externo_treino.csv")
    if os.path.exists(caminho):
        dev += [(l["nome"], l["texto"], l["categoria"], f"externo:{l['fonte']}") for l in ler_csv(caminho)]
    return dev, teste_sub, indep


def carregar_externo_teste():
    caminho = os.path.join(DATASET, "externo_teste.csv")
    if not os.path.exists(caminho):
        return []
    return [(l["nome"], l["texto"], l["categoria"], f"externo:{l['fonte']}") for l in ler_csv(caminho)]


def carregar_reais():
    """Ficheiros reais em dataset/teste_real/<categoria>/ (nunca usados no treino)."""
    from extract import extrair
    reais = []
    for cat in TEXTO + ["Código", "Fotografias", "Capturas de ecrã"]:
        for p in sorted(glob.glob(os.path.join(DATASET, "teste_real", cat, "*"))):
            with open(p, "rb") as f:
                info = extrair(os.path.basename(p), None, f.read())
            reais.append((info["nome"], info["texto"], cat, "real"))
    return reais


def X_de(itens, modo="normal", rep=1, seed=0):
    r = random.Random(seed)
    out = []
    for nome, texto, _, _ in itens:
        if modo == "generico":
            nome = r.choice(GENERICOS) + ext(nome)
        if modo == "so_nome":
            texto = ""
        out.append(preparar_texto(nome, ext(nome), texto, rep_nome=rep))
    return out


def y_de(itens):
    return np.array([c for _, _, c, _ in itens])


def f1_texto(y, p):
    m = np.isin(y, TEXTO)
    return f1_score(y[m], p[m], labels=TEXTO, average="macro", zero_division=0)


# ------------------------------------------------------------------ CV por subtipo
def avaliar_config(cfg, dev, folds):
    y = y_de(dev)
    Xn = X_de(dev, "normal", cfg["rep_nome"])
    Xg = X_de(dev, "generico", cfg["rep_nome"], seed=7)
    res = {"normal": [], "generico": [], "treino": [], "logloss": [], "silenciosos": [], "cobertura": []}
    for tr, va in folds:
        m = novo_pipeline(cfg.get("alg", "logreg"), **cfg).fit([Xn[i] for i in tr], y[tr])
        res["treino"].append(f1_texto(y[tr], m.predict([Xn[i] for i in tr])))
        res["normal"].append(f1_texto(y[va], m.predict([Xn[i] for i in va])))
        res["generico"].append(f1_texto(y[va], m.predict([Xg[i] for i in va])))
        P = m.predict_proba([Xn[i] for i in va])
        res["logloss"].append(log_loss(y[va], P, labels=m.classes_))
        conf, pred = P.max(1), m.classes_[P.argmax(1)]
        # erro silencioso = errado E com confiança >= limiar -> vai para a categoria errada sem
        # passar pelo "Por rever". É o pior erro para o utilizador.
        res["silenciosos"].append(float(((pred != y[va]) & (conf >= LIMIAR)).mean()))
        res["cobertura"].append(float((conf >= LIMIAR).mean()))
    return cfg, {k: (float(np.mean(v)), float(np.std(v))) for k, v in res.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--rapido", action="store_true")
    a = ap.parse_args()
    os.makedirs(RELATORIO, exist_ok=True)
    dev, teste_sub, indep = carregar()
    reais = carregar_reais()
    externos = carregar_externo_teste()
    print(f"dev={len(dev)}  teste_subtipos={len(teste_sub)}  independente={len(indep)}  "
          f"externos={len(externos)}  reais={len(reais)}")
    print("dev por categoria:", dict(Counter(y_de(dev))))
    grupos = np.array([g for *_, g in dev])
    folds = list(GroupKFold(5).split(dev, y_de(dev), grupos))
    resultados = {"tamanhos": {"dev": len(dev), "teste_subtipos": len(teste_sub),
                               "independente": len(indep), "externos": len(externos), "reais": len(reais),
                               "grupos_dev": int(len(set(grupos)))}}

    # ---- 0. Linha de base: o modelo da Milestone 2 (só sementes, nome x2, C=5, sem chars, min_df=1)
    base_cfg = {"rep_nome": 2, "C": 5.0, "min_df": 1, "max_df": 1.0, "chars": False}
    sem = [d for d in dev if d[3].startswith("semente:")]
    base = novo_pipeline("logreg", **base_cfg).fit(X_de(sem, rep=2), y_de(sem))

    # ---- 1. Grelha de hiperparâmetros com CV por subtipo
    Cs = [0.1, 0.3, 1, 3, 10, 30, 100]
    grelha = []
    for rep in ([1, 2] if not a.rapido else [1]):
        for chars in [False, True]:
            for min_df in ([1, 2] if not a.rapido else [2]):
                for C in Cs:
                    grelha.append({"alg": "logreg", "rep_nome": rep, "chars": chars, "min_df": min_df,
                                   "max_df": 0.5, "C": C})
                for alpha in [0.01, 0.03, 0.1, 0.3, 1.0, 3.0]:
                    grelha.append({"alg": "nb", "rep_nome": rep, "chars": chars, "min_df": min_df,
                                   "max_df": 0.5, "C": 1.0, "alpha": alpha})
    print(f"A avaliar {len(grelha)} configurações x 5 folds...")
    saidas = Parallel(n_jobs=-1)(delayed(avaliar_config)(c, dev, folds) for c in grelha)
    tabela = []
    for cfg, r in saidas:
        robustez = (r["normal"][0] + r["generico"][0]) / 2
        tabela.append({**cfg, "f1_treino": r["treino"][0], "f1_val": r["normal"][0], "f1_val_dp": r["normal"][1],
                       "f1_val_generico": r["generico"][0], "robustez": robustez,
                       "logloss_val": r["logloss"][0], "erros_silenciosos": r["silenciosos"][0],
                       "cobertura": r["cobertura"][0],
                       "custo": (1 - r["cobertura"][0]) + CUSTO_SILENCIOSO * r["silenciosos"][0]})
    tabela.sort(key=lambda t: -t["robustez"])
    resultados["grelha"] = tabela
    melhor = tabela[0]
    print("Top 5:")
    for t in tabela[:5]:
        print({k: (round(v, 3) if isinstance(v, float) else v) for k, v in t.items()})

    # Regra de 1 desvio-padrão: todas as configs a menos de 1 dp da melhor são "empates
    # estatísticos" na qualidade da classificação. Entre elas escolhemos a de menor CUSTO PARA O
    # UTILIZADOR, porque a confiança decide o "Por rever":
    #     custo = (ficheiros que vão para "Por rever") + 3 x (erros silenciosos)
    # erro silencioso = categoria errada com confiança >= 0.6 (o utilizador nem é avisado).
    # Em empate de custo, a config mais regularizada (C menor / alpha maior).
    limite = melhor["robustez"] - melhor["f1_val_dp"]
    empatadas = [t for t in tabela if t["robustez"] >= limite]
    escolhido = min(empatadas, key=lambda t: (round(t["custo"], 3),
                                              t["C"] if t["alg"] == "logreg" else -t["alpha"]))
    resultados["empatadas"] = len(empatadas)
    resultados["melhor"] = melhor
    resultados["escolhido"] = escolhido
    print("Escolhido (regra 1-dp):", escolhido)
    cfg = {k: escolhido[k] for k in ("alg", "rep_nome", "chars", "min_df", "max_df", "C") if k in escolhido}
    if escolhido["alg"] == "nb":
        cfg["alpha"] = escolhido["alpha"]

    # ---- 2. Curva de validação: varia SÓ o parâmetro de regularização da família escolhida
    #      (alpha no Naive Bayes, C na Regressão Logística), com o resto fixo
    param = "alpha" if cfg["alg"] == "nb" else "C"
    curva = [t for t in tabela if t["alg"] == cfg["alg"] and t["rep_nome"] == cfg["rep_nome"]
             and t["chars"] == cfg["chars"] and t["min_df"] == cfg["min_df"]]
    curva.sort(key=lambda t: t[param])
    resultados["curva_validacao"] = {"param": param, "pontos": [
        {"x": t[param], "treino": t["f1_treino"], "val": t["f1_val"], "val_dp": t["f1_val_dp"],
         "val_generico": t["f1_val_generico"], "custo": t["custo"]} for t in curva]}

    # ---- 3. Curva de aprendizagem
    curva_A = []
    rng = np.random.RandomState(0)
    y = y_de(dev)
    Xn = X_de(dev, rep=cfg["rep_nome"])
    for frac in [0.1, 0.2, 0.35, 0.5, 0.75, 1.0]:
        tr_s, va_s = [], []
        for tr, va in folds:
            sub = rng.choice(tr, max(30, int(len(tr) * frac)), replace=False)
            m = novo_pipeline(cfg["alg"], **cfg).fit([Xn[i] for i in sub], y[sub])
            tr_s.append(f1_texto(y[sub], m.predict([Xn[i] for i in sub])))
            va_s.append(f1_texto(y[va], m.predict([Xn[i] for i in va])))
        curva_A.append({"n": int(len(folds[0][0]) * frac), "treino": float(np.mean(tr_s)),
                        "val": float(np.mean(va_s)), "val_dp": float(np.std(va_s))})
        print("curva aprendizagem", curva_A[-1])
    resultados["curva_aprendizagem"] = curva_A

    # ---- 4. Modelo final (treinado em todo o dev) vs linha de base, nos conjuntos de teste
    final = novo_pipeline(cfg["alg"], **cfg).fit(Xn, y)
    conjuntos = {"subtipos_novos": teste_sub, "independente": indep}
    if externos:
        conjuntos["externos"] = externos
    if reais:
        conjuntos["reais"] = reais
    testes = {}
    for nome_c, itens in conjuntos.items():
        yt = y_de(itens)
        testes[nome_c] = {}
        for modo in ["normal", "generico", "so_nome"]:
            pf = final.predict(X_de(itens, modo, cfg["rep_nome"], seed=11))
            pb = base.predict(X_de(itens, modo, 2, seed=11))
            testes[nome_c][modo] = {"final_f1": f1_texto(yt, pf), "final_acc": float(accuracy_score(yt, pf)),
                                    "base_f1": f1_texto(yt, pb), "base_acc": float(accuracy_score(yt, pb))}
        # confiança / limiar
        P = final.predict_proba(X_de(itens, "normal", cfg["rep_nome"]))
        conf = P.max(1)
        pred = final.classes_[P.argmax(1)]
        acima = conf >= LIMIAR
        testes[nome_c]["limiar"] = {
            "cobertura": float(acima.mean()),
            "exatidao_acima": float((pred[acima] == yt[acima]).mean()) if acima.any() else None,
            "exatidao_abaixo": float((pred[~acima] == yt[~acima]).mean()) if (~acima).any() else None,
            "conf_media_certos": float(conf[pred == yt].mean()),
            "conf_media_errados": float(conf[pred != yt].mean()) if (pred != yt).any() else None,
        }
        testes[nome_c]["confusao"] = confusion_matrix(yt, pred, labels=TEXTO).tolist()
        erros = [(itens[i][0], itens[i][2], pred[i], round(float(conf[i]), 2), itens[i][1][:90])
                 for i in range(len(itens)) if pred[i] != yt[i]]
        testes[nome_c]["erros"] = erros[:15]
        print(nome_c, json.dumps({k: v for k, v in testes[nome_c].items() if k not in ("confusao", "erros")},
                                 ensure_ascii=False))
    resultados["testes"] = testes

    # Calibração (teste de subtipos novos): exatidão por intervalo de confiança
    P = final.predict_proba(X_de(teste_sub + indep, "normal", cfg["rep_nome"]))
    yt = y_de(teste_sub + indep)
    conf, pred = P.max(1), final.classes_[P.argmax(1)]
    bins = [0, .4, .5, .6, .7, .8, .9, 1.01]
    resultados["calibracao"] = [{"de": bins[i], "ate": min(bins[i + 1], 1.0),
                                 "n": int(((conf >= bins[i]) & (conf < bins[i + 1])).sum()),
                                 "exatidao": float((pred == yt)[(conf >= bins[i]) & (conf < bins[i + 1])].mean())
                                 if ((conf >= bins[i]) & (conf < bins[i + 1])).any() else None}
                                for i in range(len(bins) - 1)]

    # Termos com mais peso por categoria (para ver se o modelo aprendeu coisas com sentido)
    nomes = final.named_steps["tfidf"].get_feature_names_out()
    clf = final.named_steps["clf"]
    # LogReg: coeficientes. CNB: feature_log_prob_ (já é -log P(termo | complemento)); subtrai-se a
    # média entre classes para ficar só o que distingue a categoria das outras
    pesos = clf.coef_ if cfg["alg"] == "logreg" else clf.feature_log_prob_ - clf.feature_log_prob_.mean(0)
    top = {}
    for i, c in enumerate(final.classes_):
        if c in TEXTO:
            idx = np.argsort(pesos[i])[::-1]
            top[c] = [nomes[j].split("__", 1)[1] for j in idx if nomes[j].startswith("palavras__")][:20]
    resultados["termos_top"] = top
    resultados["config_final"] = cfg

    with open(os.path.join(RELATORIO, "resultados.json"), "w", encoding="utf-8") as f:
        json.dump(resultados, f, ensure_ascii=False, indent=1, default=str)
    graficos(resultados)
    print("Resultados em relatorio/resultados.json")


def graficos(res):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    plt.rcParams.update({"font.size": 10, "axes.spines.top": False, "axes.spines.right": False})
    AZUL, LARANJA, CINZA = "#2a6fdb", "#e8833a", "#8a8a8a"

    cv = res["curva_validacao"]
    param, pts = cv["param"], cv["pontos"]
    xs = [p["x"] for p in pts]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    ax.plot(xs, [p["treino"] for p in pts], "o-", color=AZUL, label="Treino")
    ax.plot(xs, [p["val"] for p in pts], "o-", color=LARANJA, label="Validação (subtipos não vistos)")
    ax.fill_between(xs, [p["val"] - p["val_dp"] for p in pts], [p["val"] + p["val_dp"] for p in pts],
                    color=LARANJA, alpha=.15)
    ax.plot(xs, [p["val_generico"] for p in pts], "s--", color=CINZA, label="Validação c/ nome genérico")
    esc = res["escolhido"][param]
    ax.axvline(esc, color="k", lw=.8, ls=":")
    ax.set_xscale("log")
    if param == "alpha":
        ax.set_xlabel("alpha (suavização do Naive Bayes)\n← menos regularização (overfitting)   mais regularização (underfitting) →")
    else:
        ax.set_xlabel("C (inverso da regularização)\n← mais regularização (underfitting)   menos regularização (overfitting) →")
    ax.set_ylabel("F1 macro (categorias de texto)")
    ax.set_title(f"Curva de validação ({param} escolhido = {esc})")
    lo = min(p["val_generico"] for p in pts) - 0.06
    ax.set_ylim(lo, 1.01)
    ax.legend(frameon=False, loc="lower left", fontsize=8, ncol=2)
    fig.tight_layout(); fig.savefig(os.path.join(RELATORIO, "curva_validacao.png"), dpi=150); plt.close(fig)

    ca = res["curva_aprendizagem"]
    n = [p["n"] for p in ca]
    fig, ax = plt.subplots(figsize=(6.4, 4))
    ax.plot(n, [p["treino"] for p in ca], "o-", color=AZUL, label="Treino")
    ax.plot(n, [p["val"] for p in ca], "o-", color=LARANJA, label="Validação (subtipos não vistos)")
    ax.fill_between(n, [p["val"] - p["val_dp"] for p in ca], [p["val"] + p["val_dp"] for p in ca],
                    color=LARANJA, alpha=.15)
    ax.set_xlabel("N.º de exemplos de treino"); ax.set_ylabel("F1 macro (categorias de texto)")
    ax.set_title("Curva de aprendizagem")
    ax.legend(frameon=False, loc="lower right")
    fig.tight_layout(); fig.savefig(os.path.join(RELATORIO, "curva_aprendizagem.png"), dpi=150); plt.close(fig)

    t = res["testes"]
    # o F1 macro só faz sentido com várias categorias; os ficheiros reais (poucos, 1 categoria)
    # ficam só na tabela do relatório, com a exatidão
    conj = [c for c in t if sum(1 for linha in t[c]["confusao"] if sum(linha)) > 1]
    # nos documentos externos só há 2 categorias (Académico e Faturas): usa-se a exatidão
    met = {c: ("acc" if c == "externos" else "f1") for c in conj}
    modos = [("normal", "Nome + conteúdo"), ("generico", "Nome genérico"), ("so_nome", "Só o nome")]
    fig, axs = plt.subplots(1, len(conj), figsize=(4 * len(conj), 3.8), sharey=True)
    axs = np.atleast_1d(axs)
    for ax, c in zip(axs, conj):
        x = np.arange(len(modos))
        k = met[c]
        ax.bar(x - .2, [t[c][m][f"base_{k}"] for m, _ in modos], .4, color=CINZA, label="Milestone 2")
        ax.bar(x + .2, [t[c][m][f"final_{k}"] for m, _ in modos], .4, color=AZUL, label="Milestone 3")
        for i, (m, _) in enumerate(modos):
            ax.text(i - .2, t[c][m][f"base_{k}"] + .01, f"{t[c][m][f'base_{k}']:.2f}", ha="center", fontsize=8)
            ax.text(i + .2, t[c][m][f"final_{k}"] + .01, f"{t[c][m][f'final_{k}']:.2f}", ha="center", fontsize=8)
        ax.set_xticks(x, [l for _, l in modos], fontsize=8)
        ax.set_title({"subtipos_novos": "Subtipos nunca vistos\n(F1 macro)",
                      "independente": "Teste independente\n(F1 macro)",
                      "externos": "Documentos reais externos\n(exatidão)"}.get(c, c), fontsize=10)
        ax.set_ylim(0, 1.08)
    axs[0].set_ylabel("Pontuação"); axs[0].legend(frameon=False, fontsize=8, loc="upper right")
    fig.suptitle("Teste final: modelo antigo vs novo")
    fig.tight_layout(); fig.savefig(os.path.join(RELATORIO, "comparacao_testes.png"), dpi=150); plt.close(fig)

    M = np.array(t["independente"]["confusao"])
    fig, ax = plt.subplots(figsize=(5, 4))
    ax.imshow(M, cmap="Blues")
    rot = ["Académico", "Doc. pessoais", "Faturas e fin."]
    ax.set_xticks(range(3), rot); ax.set_yticks(range(3), rot)
    for i in range(3):
        for j in range(3):
            ax.text(j, i, M[i, j], ha="center", va="center", color="white" if M[i, j] > M.max() / 2 else "black")
    ax.set_xlabel("Previsto"); ax.set_ylabel("Real"); ax.set_title("Matriz de confusão – teste independente")
    fig.tight_layout(); fig.savefig(os.path.join(RELATORIO, "matriz_confusao.png"), dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
