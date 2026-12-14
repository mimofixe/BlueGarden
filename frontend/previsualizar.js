// Blue Garden — pré-visualização de ficheiros e miniaturas das imagens.
// Usado pelo app.js. Os ficheiros estão cifrados no servidor e precisam do token,
// por isso são pedidos com api() e mostrados a partir de um blob (URL.createObjectURL).

const PREVIEW_TEXTO_MAX = 1024 * 1024;      // texto: só até 1 MB
const MINIATURA_MAX = 8 * 1024 * 1024;      // miniaturas: só imagens até 8 MB
const MINIATURA_LADO = 320;                 // px (as miniaturas são reduzidas antes de guardar)
const EXT_TEXTO = /\.(txt|md|csv|log|json|xml|ya?ml|ini|cfg|conf|py|js|ts|java|c|cpp|h|cs|go|rs|rb|php|html|css|sh|sql|kt|swift)$/i;

function tipoPreview(f) {
  const mime = (f.tipo_mime || "").toLowerCase();
  if (/^image\/(png|jpe?g|gif|webp|bmp|svg\+xml|avif)$/.test(mime)) return "imagem";
  if (mime === "application/pdf" || /\.pdf$/i.test(f.nome)) return "pdf";
  if (mime.startsWith("video/")) return "video";
  if (mime.startsWith("audio/")) return "audio";
  if (mime.startsWith("text/") || mime === "application/json" || EXT_TEXTO.test(f.nome)) return "texto";
  return null;
}

// ---------- janela de pré-visualização ----------

const preview = { id: null, url: null, pedido: 0 };

function idsVisiveis() {
  return [...document.querySelectorAll("#conteudo [data-ficheiro]")].map((c) => c.dataset.ficheiro);
}

async function abrirPreview(id) {
  const f = estado.itens.get(id);
  if (!f) return;
  const d = $("dialogo-preview");
  preview.id = id;
  const pedido = ++preview.pedido;
  limparUrlPreview();

  $("preview-nome").textContent = f.nome;
  const cat = f.estado === "CATEGORIZADO" ? f.categoria : f.estado === "SEM_IA" ? "Sem categoria" : "Na fila da IA";
  $("preview-detalhes").textContent = `${tamanho(f.tamanho)} · ${cat} · ${new Date(f.criado_em).toLocaleDateString("pt-PT")}`;
  const ids = idsVisiveis(), i = ids.indexOf(id);
  $("preview-anterior").disabled = i <= 0;
  $("preview-seguinte").disabled = i < 0 || i >= ids.length - 1;
  if (!d.open) d.showModal();

  const tipo = tipoPreview(f);
  const corpo = $("preview-corpo");
  if (!tipo || (tipo === "texto" && f.tamanho > PREVIEW_TEXTO_MAX)) {
    corpo.innerHTML = `<div class="preview-sem">
      <div class="bg-miniatura ${f.estado === "CATEGORIZADO" ? classeCategoria(f.categoria) : "cat-6"}">${svg(iconeFicheiro(f))}<span class="ext">${esc(extensao(f.nome))}</span></div>
      <strong>${tipo ? "O ficheiro é demasiado grande para pré-visualizar" : "Não há pré-visualização para este tipo de ficheiro"}</strong>
      <button type="button" class="bg-botao primario" data-preview-descarregar>Descarregar</button></div>`;
    return;
  }
  corpo.innerHTML = `<div class="preview-a-carregar">A carregar…</div>`;
  try {
    const r = await api(`/ficheiros/${id}/download`);
    let blob = await r.blob();
    if (pedido !== preview.pedido) return;   // entretanto mudou de ficheiro
    if (tipo === "pdf" && blob.type !== "application/pdf") blob = new Blob([blob], { type: "application/pdf" });
    if (tipo === "texto") {
      corpo.innerHTML = `<pre class="preview-texto"></pre>`;
      corpo.firstChild.textContent = await blob.text();
      return;
    }
    preview.url = URL.createObjectURL(blob);
    const u = preview.url;
    corpo.innerHTML = {
      imagem: `<img src="${u}" alt="${esc(f.nome)}">`,
      pdf: `<iframe src="${u}" title="${esc(f.nome)}"></iframe>`,
      video: `<video src="${u}" controls autoplay></video>`,
      audio: `<audio src="${u}" controls autoplay></audio>`,
    }[tipo];
  } catch (e) {
    if (pedido === preview.pedido) corpo.innerHTML = `<div class="preview-sem"><strong>Não foi possível abrir: ${esc(e.message)}</strong></div>`;
  }
}

function limparUrlPreview() {
  if (preview.url) URL.revokeObjectURL(preview.url);
  preview.url = null;
}

function moverPreview(passo) {
  const ids = idsVisiveis(), i = ids.indexOf(preview.id);
  const novo = ids[i + passo];
  if (novo) abrirPreview(novo);
}

function iniciarPreview() {
  const d = $("dialogo-preview");
  if (!d) return;
  $("preview-fechar").onclick = () => d.close();
  $("preview-anterior").onclick = () => moverPreview(-1);
  $("preview-seguinte").onclick = () => moverPreview(1);
  d.addEventListener("click", (e) => {
    if (e.target.closest("#preview-descarregar,[data-preview-descarregar]")) descarregar(preview.id);
    else if (e.target === d) d.close();   // clique fora da janela
  });
  d.addEventListener("keydown", (e) => {
    if (e.target.closest("video,audio")) return;
    if (e.key === "ArrowLeft") { e.preventDefault(); moverPreview(-1); }
    if (e.key === "ArrowRight") { e.preventDefault(); moverPreview(1); }
  });
  d.addEventListener("close", () => {
    preview.pedido++;
    $("preview-corpo").innerHTML = "";
    limparUrlPreview();
    document.querySelector(`[data-ficheiro="${CSS.escape(preview.id || "")}"]`)?.focus();
  });
}

// ---------- miniaturas das imagens ----------

const miniaturas = new Map();   // id -> URL da miniatura | "erro"
const filaMiniaturas = [];
let miniaturasAtivas = 0;

const observador = "IntersectionObserver" in window ? new IntersectionObserver((entradas) => {
  for (const e of entradas) {
    if (!e.isIntersecting) continue;
    observador.unobserve(e.target);
    const id = e.target.dataset.mini;
    if (!miniaturas.has(id) && !filaMiniaturas.includes(id)) { filaMiniaturas.push(id); proximaMiniatura(); }
  }
}, { rootMargin: "200px" }) : null;

const temMiniatura = (f) => tipoPreview(f) === "imagem" && f.tamanho <= MINIATURA_MAX;

// HTML do interior da miniatura de um cartão (imagem se já houver, senão o ícone)
function miniaturaHtml(f) {
  const url = miniaturas.get(f.id);
  if (url && url !== "erro") return `<img src="${url}" alt="" loading="lazy">`;
  return `${svg(iconeFicheiro(f))}<span class="ext">${esc(extensao(f.nome))}</span>`;
}

// Chamado depois de cada desenho da grelha
function observarMiniaturas() {
  if (!observador) return;
  document.querySelectorAll("#conteudo [data-mini]").forEach((el) => {
    if (!miniaturas.has(el.dataset.mini)) observador.observe(el);
  });
}

async function proximaMiniatura() {
  if (miniaturasAtivas >= 3 || !filaMiniaturas.length) return;
  const id = filaMiniaturas.shift();
  miniaturasAtivas++;
  try {
    const r = await api(`/ficheiros/${id}/download`);
    const imagem = await createImageBitmap(await r.blob());
    const escala = Math.min(1, MINIATURA_LADO / Math.max(imagem.width, imagem.height));
    const canvas = Object.assign(document.createElement("canvas"),
      { width: Math.round(imagem.width * escala), height: Math.round(imagem.height * escala) });
    canvas.getContext("2d").drawImage(imagem, 0, 0, canvas.width, canvas.height);
    imagem.close();
    const blob = await new Promise((ok) => canvas.toBlob(ok, "image/webp", 0.8));
    miniaturas.set(id, URL.createObjectURL(blob));
    const el = document.querySelector(`#conteudo [data-mini="${CSS.escape(id)}"]`);
    if (el) { el.innerHTML = miniaturaHtml({ id }); el.classList.add("com-imagem"); }
  } catch {
    miniaturas.set(id, "erro");   // ex.: SVG sem tamanho ou formato que o browser não lê
  } finally {
    miniaturasAtivas--;
    proximaMiniatura();
  }
}
