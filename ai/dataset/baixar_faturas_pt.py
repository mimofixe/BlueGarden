"""Descarrega uma amostra do dataset InvoicesReceiptsPT (Hugging Face) para testar a IA.

Fonte: https://huggingface.co/datasets/Francisco-Cruz/InvoicesReceiptsPT (licença Apache-2.0)
São fotografias reais de faturas e talões portugueses (~1000 imagens, ~600 KB cada).
Não é preciso conta no Hugging Face.

Uso (dentro da pasta ai, com o .venv):
    python dataset/baixar_faturas_pt.py            # 60 imagens ao acaso (~40 MB)
    python dataset/baixar_faturas_pt.py --n 150

As imagens ficam em dataset/externo/InvoicesReceiptsPT/ (fora do git).
"""
import argparse
import json
import os
import random
import re
import urllib.request

REPO = "Francisco-Cruz/InvoicesReceiptsPT"
API = f"https://huggingface.co/api/datasets/{REPO}/tree/main/1_Images"
RAW = f"https://huggingface.co/datasets/{REPO}/resolve/main/"
DESTINO = os.path.join(os.path.dirname(os.path.abspath(__file__)), "externo", "InvoicesReceiptsPT")
CABECALHOS = {"User-Agent": "blue-garden-dataset/1.0"}


def pedir(url):
    return urllib.request.urlopen(urllib.request.Request(url, headers=CABECALHOS), timeout=60)


def listar_imagens():
    """A API do Hugging Face devolve no máximo 1000 entradas por página (cabeçalho Link)."""
    url, caminhos = API, []
    while url:
        with pedir(url) as r:
            caminhos += [e["path"] for e in json.load(r) if e["type"] == "file"]
            seguinte = re.search(r'<([^>]+)>;\s*rel="next"', r.headers.get("Link", ""))
        url = seguinte.group(1) if seguinte else None
    return [c for c in caminhos if c.lower().endswith((".jpg", ".jpeg", ".png"))]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=60, help="quantas imagens descarregar")
    ap.add_argument("--semente", type=int, default=2026)
    a = ap.parse_args()

    os.makedirs(DESTINO, exist_ok=True)
    print("A listar as imagens do dataset...")
    imagens = listar_imagens()
    print(f"{len(imagens)} imagens no dataset; vou descarregar {min(a.n, len(imagens))}.")
    amostra = random.Random(a.semente).sample(imagens, min(a.n, len(imagens)))

    for i, caminho in enumerate(amostra, 1):
        destino = os.path.join(DESTINO, os.path.basename(caminho))
        if os.path.exists(destino):
            continue
        with pedir(RAW + caminho) as r, open(destino, "wb") as f:
            f.write(r.read())
        print(f"  [{i}/{len(amostra)}] {os.path.basename(caminho)}")
    print(f"Pronto: {DESTINO}")


if __name__ == "__main__":
    main()
