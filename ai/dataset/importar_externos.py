"""Converte os datasets externos (reais) para o formato do Blue Garden e divide-os em treino/teste.

Fontes (descarregadas para dataset/externo/, que está fora do git):
  - arxiv_data.csv          Kaggle "arXiv Paper Abstracts" (spsayakpaul)       -> Académico
  - researchppr.csv         Kaggle "NLP Research Papers Dataset" (subhamjain)  -> Académico
  - InvoicesReceiptsPT/     Hugging Face "Francisco-Cruz/InvoicesReceiptsPT"   -> Faturas e finanças
                            (fotografias de talões; o texto vem do OCR do extract.py)

Saída (pequena, vai para o git e para a imagem Docker):
  - dataset/externo_treino.csv   usado pelo train.py
  - dataset/externo_teste.csv    só para avaliação (avaliar_externos.py), NUNCA para treino

A divisão é feita uma vez, com semente fixa, e cada documento fica só num dos lados.
Uso:  python dataset/importar_externos.py
"""
import csv
import glob
import os
import random
import re
import sys

AQUI = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(AQUI))
EXTERNO = os.path.join(AQUI, "externo")
SEMENTE = 2026
MAX_TEXTO = 20000

# Quantos exemplos de cada fonte vão para treino e para teste.
# Os artigos (arXiv e NLP papers) ficam SÓ para teste: na experiência com 200 + 70 artigos no treino
# (ARXIV_TREINO = 200, PAPERS_TREINO = 70) o modelo aprendeu "inglês = Académico" e os contratos
# de arrendamento em inglês passaram a Académico (F1 em subtipos novos 0,893 -> 0,849), sem ganho
# real nos artigos (já acertava 99%). Ver o relatório da Milestone 3, secção 13.
ARXIV_TREINO, ARXIV_TESTE = 0, 500
PAPERS_TREINO = 0             # todos (~111) vão para teste
FATURAS_FRACAO_TREINO = 0.5   # as fotos de talões ajudam muito e não estragam nada: metade para treino

# Os datasets não têm nomes de ficheiro: usamos nomes genéricos para o modelo ter de ler o conteúdo
NOMES_GENERICOS = ["documento", "Documento1", "download", "download (2)", "paper", "artigo", "ficheiro",
                   "scan", "untitled", "file", "doc", "anexo", "{num}", "2104.{num}", "main"]


def limpar(texto):
    return re.sub(r"\s+", " ", texto or "").strip()[:MAX_TEXTO]


def nome_generico(r, ext=".pdf"):
    return r.choice(NOMES_GENERICOS).replace("{num}", str(r.randint(10000, 99999))) + ext


def arxiv(r):
    caminho = os.path.join(EXTERNO, "arxiv_data.csv")
    if not os.path.exists(caminho):
        print("  (sem arxiv_data.csv)")
        return [], []
    csv.field_size_limit(10**9)
    vistos, linhas = set(), []
    with open(caminho, encoding="utf-8-sig") as f:
        for l in csv.DictReader(f):
            titulo = limpar(l["titles"])
            if titulo.lower() in vistos:  # o dataset tem muitos títulos repetidos
                continue
            vistos.add(titulo.lower())
            linhas.append(("Académico", nome_generico(r), limpar(f"{titulo}. {l['summaries']}"), "arxiv"))
    amostra = r.sample(linhas, min(len(linhas), ARXIV_TREINO + ARXIV_TESTE))
    return amostra[:ARXIV_TREINO], amostra[ARXIV_TREINO:]


def papers(r):
    caminho = os.path.join(EXTERNO, "researchppr.csv")
    if not os.path.exists(caminho):
        print("  (sem researchppr.csv)")
        return [], []
    csv.field_size_limit(10**9)
    linhas = []
    with open(caminho, encoding="utf-8-sig", errors="ignore") as f:
        for l in csv.DictReader(f):
            l = {k.strip(): v for k, v in l.items() if k}
            texto = limpar(l.get("article", ""))
            if len(texto) > 200:
                # o texto vem sem maiúsculas e com marcas "@xcite"/"@xmath" da extração original
                texto = re.sub(r"@x\w+", " ", texto)
                linhas.append(("Académico", nome_generico(r), limpar(texto), "nlp_papers"))
    r.shuffle(linhas)
    return linhas[:PAPERS_TREINO], linhas[PAPERS_TREINO:]


def faturas(r):
    from extract import extrair
    caminhos = sorted(glob.glob(os.path.join(EXTERNO, "InvoicesReceiptsPT", "*.jp*g")))
    if not caminhos:
        print("  (sem imagens em InvoicesReceiptsPT/)")
        return [], []
    linhas = []
    for i, p in enumerate(caminhos, 1):
        with open(p, "rb") as f:
            info = extrair(os.path.basename(p), "image/jpeg", f.read())
        # mantém-se o nome original (ex.: 20210428_140604.jpg): é o nome real que o telemóvel dá
        linhas.append(("Faturas e finanças", info["nome"], info["texto"], "faturas_pt"))
        print(f"  OCR {i}/{len(caminhos)}", end="\r")
    print()
    r.shuffle(linhas)
    n = int(len(linhas) * FATURAS_FRACAO_TREINO)
    return linhas[:n], linhas[n:]


def gravar(nome, linhas):
    with open(os.path.join(AQUI, nome), "w", encoding="utf-8", newline="") as f:
        w = csv.writer(f, delimiter=";")
        w.writerow(["categoria", "nome", "texto", "fonte"])
        w.writerows(linhas)


def main():
    treino, teste = [], []
    for nome, fn in (("arXiv", arxiv), ("NLP papers", papers), ("Faturas PT", faturas)):
        print(f"{nome}...")
        tr, te = fn(random.Random(f"{SEMENTE}-{nome}"))
        print(f"  treino={len(tr)} teste={len(te)}")
        treino += tr
        teste += te
    gravar("externo_treino.csv", treino)
    gravar("externo_teste.csv", teste)
    print(f"Gravado: externo_treino.csv ({len(treino)}) e externo_teste.csv ({len(teste)})")


if __name__ == "__main__":
    main()
