// Blue Garden — carregamento de ficheiros e pastas, com painel de progresso.
// Usado pelo app.js (enviar, enviarDeArrasto). Usa token, $, esc, toast e sair de comum.js.
//
// - Uma pasta (escolhida ou arrastada) mantém as subpastas: Downloads/Faturas/x.pdf
//   fica em <pasta atual>/Downloads/Faturas.
// - Cada ficheiro é enviado com XMLHttpRequest para se saber o progresso (o fetch não dá).
// - Envia 3 de cada vez; os que falham podem ser repetidos no painel.

const ENVIOS_EM_PARALELO = 3;
// Ficheiros de sistema que não interessam a ninguém
const IGNORAR = /^(desktop\.ini|thumbs\.db|\.ds_store|\._.*)$/i;

const envios = { fila: [], ativos: 0, lista: [], ultimaAtualizacao: 0 };

// ---------- ler pastas arrastadas ----------

// Devolve [{ ficheiro, caminho }] em que caminho é a pasta relativa (ex.: "Downloads/Faturas")
async function lerArrasto(dataTransfer) {
  const entradas = [...(dataTransfer.items || [])]
    .map((i) => (i.kind === "file" && i.webkitGetAsEntry ? i.webkitGetAsEntry() : null));
  if (!entradas.length || entradas.some((e) => !e)) {
    // Browser sem suporte para pastas: só ficheiros soltos
    return [...dataTransfer.files].map((ficheiro) => ({ ficheiro, caminho: "" }));
  }
  const resultado = [];
  async function percorrer(entrada, caminho) {
    if (entrada.isFile) {
      const ficheiro = await new Promise((ok, erro) => entrada.file(ok, erro));
      resultado.push({ ficheiro, caminho });
    } else if (entrada.isDirectory) {
      const leitor = entrada.createReader();
      const sub = caminho ? `${caminho}/${entrada.name}` : entrada.name;
      // readEntries devolve no máximo 100 de cada vez: ler até vir vazio
      for (;;) {
        const lote = await new Promise((ok, erro) => leitor.readEntries(ok, erro));
        if (!lote.length) break;
        for (const e of lote) await percorrer(e, sub);
      }
    }
  }
  for (const e of entradas) await percorrer(e, "");
  return resultado;
}

// Ficheiros de um <input webkitdirectory>: o caminho vem em webkitRelativePath
function lerInputPasta(ficheiros) {
  return [...ficheiros].map((ficheiro) => {
    const partes = (ficheiro.webkitRelativePath || ficheiro.name).split("/");
    partes.pop();
    return { ficheiro, caminho: partes.join("/") };
  });
}

// ---------- fila ----------

// itens: File[] ou [{ ficheiro, caminho }]
function enviar(itens, pastaDestino) {
  const base = pastaDestino ?? (estado.vista === "ficheiros" && !estado.categoria && !estado.pesquisa ? estado.pasta : "/");
  const novos = [...itens]
    .map((i) => (i instanceof File ? { ficheiro: i, caminho: "" } : i))
    .filter((i) => !IGNORAR.test(i.ficheiro.name))
    .map((i) => ({
      ficheiro: i.ficheiro,
      pasta: i.caminho ? juntar(base, i.caminho) : base,
      estado: "espera",   // espera | envio | feito | erro
      carregado: 0,
      erro: "",
    }));
  if (!novos.length) return;
  envios.lista.push(...novos);
  envios.fila.push(...novos);
  desenharEnvios();
  bombear();
}

async function enviarDeArrasto(dataTransfer, pastaDestino) {
  try {
    enviar(await lerArrasto(dataTransfer), pastaDestino);
  } catch (e) {
    toast(`Não foi possível ler a pasta: ${e.message}`);
  }
}

function bombear() {
  while (envios.ativos < ENVIOS_EM_PARALELO && envios.fila.length) {
    const item = envios.fila.shift();
    envios.ativos++;
    enviarUm(item).finally(() => {
      envios.ativos--;
      atualizarSeFizerSentido();
      bombear();
      if (!envios.ativos && !envios.fila.length) terminou();
      desenharEnvios();   // depois de ativos-- para o título passar a "carregados"
    });
  }
}

function enviarUm(item) {
  return new Promise((resolver) => {
    const fd = new FormData();
    fd.append("ficheiro", item.ficheiro);
    fd.append("pasta", item.pasta);
    const xhr = new XMLHttpRequest();
    item.xhr = xhr;
    item.estado = "envio";
    item.carregado = 0;
    xhr.open("POST", "/api/ficheiros");
    xhr.setRequestHeader("Authorization", `Bearer ${token}`);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable) { item.carregado = e.loaded / e.total; desenharEnviosDepois(); }
    };
    xhr.onload = () => {
      if (xhr.status === 401) { sair(); return; }
      if (xhr.status >= 200 && xhr.status < 300) {
        item.estado = "feito"; item.carregado = 1;
      } else {
        item.estado = "erro";
        try { const d = JSON.parse(xhr.responseText); item.erro = typeof d.detail === "string" ? d.detail : `Erro ${xhr.status}`; }
        catch { item.erro = `Erro ${xhr.status}`; }
      }
      desenharEnvios(); resolver();
    };
    xhr.onerror = () => { item.estado = "erro"; item.erro = "Sem ligação ao servidor"; desenharEnvios(); resolver(); };
    xhr.onabort = () => { item.estado = "erro"; item.erro = "Cancelado"; desenharEnvios(); resolver(); };
    xhr.send(fd);
    desenharEnvios();
  });
}

// Enquanto envia, mostra os ficheiros novos na pasta no máximo a cada 2 s
function atualizarSeFizerSentido() {
  if (Date.now() - envios.ultimaAtualizacao < 2000) return;
  envios.ultimaAtualizacao = Date.now();
  if (typeof atualizarTudo === "function") atualizarTudo();
}

function terminou() {
  const erros = envios.lista.filter((i) => i.estado === "erro").length;
  const feitos = envios.lista.filter((i) => i.estado === "feito").length;
  toast(erros ? `${feitos} ${feitos === 1 ? "carregado" : "carregados"}, ${erros} com erro` : `${feitos === 1 ? "1 ficheiro carregado" : `${feitos} ficheiros carregados`}`);
  envios.ultimaAtualizacao = 0;
  if (typeof atualizarTudo === "function") atualizarTudo();
  if (typeof carregarArmazenamento === "function") carregarArmazenamento();
}

function repetirFalhados() {
  const falhados = envios.lista.filter((i) => i.estado === "erro");
  falhados.forEach((i) => { i.estado = "espera"; i.erro = ""; i.carregado = 0; });
  envios.fila.push(...falhados);
  desenharEnvios();
  bombear();
}

function cancelarTudo() {
  const pendentes = envios.fila.splice(0);
  pendentes.forEach((i) => { i.estado = "erro"; i.erro = "Cancelado"; });
  envios.lista.filter((i) => i.estado === "envio").forEach((i) => i.xhr?.abort());
  desenharEnvios();
}

function fecharPainel() {
  if (envios.ativos || envios.fila.length) return;
  envios.lista = [];
  desenharEnvios();
}

// ---------- painel ----------

let pedidoDesenho = 0;
function desenharEnviosDepois() {
  if (!pedidoDesenho) pedidoDesenho = requestAnimationFrame(() => { pedidoDesenho = 0; desenharEnvios(); });
}

const ROTULO = { espera: "À espera", envio: "", feito: "Carregado", erro: "" };

function desenharEnvios() {
  const painel = $("painel-envios");
  if (!painel) return;
  const l = envios.lista;
  painel.hidden = !l.length;
  document.body.classList.toggle("com-envios", !!l.length);
  if (!l.length) return;

  const feitos = l.filter((i) => i.estado === "feito").length;
  const erros = l.filter((i) => i.estado === "erro").length;
  const aDecorrer = envios.ativos > 0 || envios.fila.length > 0;
  const bytesTotal = l.reduce((s, i) => s + i.ficheiro.size, 0) || 1;
  const bytesFeitos = l.reduce((s, i) => s + i.ficheiro.size * (i.estado === "feito" ? 1 : i.carregado), 0);
  const pct = Math.round((bytesFeitos / bytesTotal) * 100);

  $("envios-titulo").textContent = aDecorrer
    ? `A carregar… ${feitos} de ${l.length} (${pct}%)`
    : erros ? `${feitos} ${feitos === 1 ? "carregado" : "carregados"}, ${erros} com erro` : `${l.length === 1 ? "1 ficheiro carregado" : `${l.length} ficheiros carregados`}`;
  $("envios-barra").style.width = `${aDecorrer ? pct : 100}%`;
  $("envios-barra").parentElement.setAttribute("aria-valuenow", String(aDecorrer ? pct : 100));
  $("envios-barra").classList.toggle("com-erro", !aDecorrer && erros > 0);
  $("envios-repetir").hidden = aDecorrer || !erros;
  $("envios-cancelar").hidden = !aDecorrer;
  $("envios-fechar").hidden = aDecorrer;

  // Mostra primeiro os que estão a enviar e os erros; no máximo 200 linhas
  const ordem = { envio: 0, erro: 1, espera: 2, feito: 3 };
  const visiveis = [...l].sort((a, b) => ordem[a.estado] - ordem[b.estado]).slice(0, 200);
  $("envios-lista").innerHTML = visiveis.map((i) => `
    <li class="envio-${i.estado}">
      <div class="envio-nome" title="${esc(juntar(i.pasta, i.ficheiro.name))}">
        <span>${esc(i.ficheiro.name)}</span>
        <small>${esc(i.pasta === "/" ? "Os meus ficheiros" : i.pasta.slice(1).split("/").join(" / "))} · ${tamanho(i.ficheiro.size)}</small>
      </div>
      <div class="envio-estado">${
        i.estado === "envio" ? `<span class="mini-barra"><span style="width:${Math.round(i.carregado * 100)}%"></span></span>`
        : i.estado === "erro" ? `<span class="envio-erro" title="${esc(i.erro)}">${esc(i.erro)}</span>`
        : ROTULO[i.estado]}</div>
    </li>`).join("") + (l.length > 200 ? `<li class="envio-mais">+ ${l.length - 200} ficheiros</li>` : "");
}

function iniciarPainelEnvios() {
  if (!$("painel-envios")) return;
  $("envios-repetir").onclick = repetirFalhados;
  $("envios-cancelar").onclick = cancelarTudo;
  $("envios-fechar").onclick = fecharPainel;
  $("envios-minimizar").onclick = () => {
    const p = $("painel-envios");
    p.classList.toggle("minimizado");
    $("envios-minimizar").setAttribute("aria-expanded", String(!p.classList.contains("minimizado")));
  };
  // Avisar antes de fechar a página a meio de um carregamento
  addEventListener("beforeunload", (e) => {
    if (envios.ativos || envios.fila.length) { e.preventDefault(); e.returnValue = ""; }
  });
}
