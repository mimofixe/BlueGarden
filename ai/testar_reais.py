"""Testa a IA completa (regras + modelo) em ficheiros REAIS, ficheiro a ficheiro.

Os ficheiros ficam em dataset/teste_real/<Categoria>/ — o nome da pasta é a categoria
certa. Estes ficheiros NUNCA entram no treino (train.py não lê esta pasta).

Uso:
    python testar_reais.py                 # tabela no ecrã + relatorio/teste_real.csv
    python testar_reais.py --nome-generico # repete o teste com nomes tipo "documento.pdf"
"""
import argparse
import csv
import os
import sys
import warnings
from collections import Counter, defaultdict

warnings.filterwarnings("ignore")

AQUI = os.path.dirname(os.path.abspath(__file__))
PASTA = os.path.join(AQUI, "dataset", "teste_real")
CATEGORIAS = ["Académico", "Documentos pessoais", "Faturas e finanças",
              "Código", "Fotografias", "Capturas de ecrã"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--nome-generico", action="store_true",
                    help="troca o nome de cada ficheiro por 'documento<ext>' (testa se a IA lê o conteúdo)")
    a = ap.parse_args()

    from classifier import CAMINHO_MODELO, Classificador
    from extract import extrair
    import worker  # usa exatamente a mesma decisão que o worker (regras + modelo + limiar)

    if not os.path.exists(CAMINHO_MODELO):
        print("Ainda não há modelo; a treinar primeiro...")
        from train import treinar
        treinar()
    modelo = Classificador()

    linhas = []
    for cat in CATEGORIAS:
        pasta = os.path.join(PASTA, cat)
        if not os.path.isdir(pasta):
            continue
        for nome in sorted(os.listdir(pasta)):
            caminho = os.path.join(pasta, nome)
            if not os.path.isfile(caminho) or nome.startswith(".") or nome == "LEIA-ME.md":
                continue
            with open(caminho, "rb") as f:
                dados = f.read()
            nome_usado = ("documento" + os.path.splitext(nome)[1].lower()) if a.nome_generico else nome
            info = extrair(nome_usado, None, dados)
            prevista, conf, motivo = worker.decidir(info, modelo)
            linhas.append({"ficheiro": nome, "categoria_real": cat, "categoria_prevista": prevista,
                           "confianca": round(conf, 2), "certo": prevista == cat,
                           "motivo": motivo, "letras_de_texto": len(info["texto"])})

    if not linhas:
        print(f"Não há ficheiros em {PASTA}\\<Categoria>\\. Vê o LEIA-ME.md dessa pasta.")
        sys.exit(1)

    largura = min(45, max(len(l["ficheiro"]) for l in linhas))
    print(f"\n{'ficheiro':{largura}}  {'real':20} {'previsto':20} conf  ")
    print("-" * (largura + 52))
    for l in linhas:
        marca = "OK " if l["certo"] else ("?  " if l["categoria_prevista"] == "Por rever" else "ERR")
        print(f"{l['ficheiro'][:largura]:{largura}}  {l['categoria_real'][:20]:20} "
              f"{l['categoria_prevista'][:20]:20} {l['confianca']:.2f} {marca}  {l['motivo']}")

    total = len(linhas)
    certos = sum(l["certo"] for l in linhas)
    por_rever = sum(l["categoria_prevista"] == "Por rever" for l in linhas)
    errados = total - certos - por_rever
    print(f"\nTotal: {total} | certos: {certos} ({certos / total:.0%}) | "
          f"Por rever: {por_rever} ({por_rever / total:.0%}) | "
          f"errados sem aviso: {errados} ({errados / total:.0%})")

    por_cat = defaultdict(Counter)
    for l in linhas:
        por_cat[l["categoria_real"]]["total"] += 1
        por_cat[l["categoria_real"]]["certos"] += l["certo"]
    print("\nPor categoria:")
    for cat, c in por_cat.items():
        print(f"  {cat:22} {c['certos']}/{c['total']}")
    sem_texto = [l["ficheiro"] for l in linhas if l["letras_de_texto"] == 0
                 and l["categoria_real"] in CATEGORIAS[:3]]
    if sem_texto:
        print(f"\nAtenção: {len(sem_texto)} documento(s) sem texto extraído (PDF digitalizado sem OCR?): "
              + ", ".join(sem_texto[:5]))

    os.makedirs(os.path.join(AQUI, "relatorio"), exist_ok=True)
    saida = os.path.join(AQUI, "relatorio", "teste_real" + ("_nome_generico" if a.nome_generico else "") + ".csv")
    with open(saida, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(linhas[0].keys()), delimiter=";")
        w.writeheader()
        w.writerows(linhas)
    print(f"\nResultados gravados em {saida}")


if __name__ == "__main__":
    main()
