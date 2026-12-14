// Blue Garden — página "Arquitetura" das definições.
// A cada 2 s pergunta ao sistema o estado de cada componente e a que servidores
// este browser está ligado. Quando um servidor cai e o Nginx passa a ligação
// para outro, a mudança aparece nos cartões, no diagrama e no registo de eventos.

const INTERVALO = 2000;
const GRUPOS = ["nginx", "frontends", "backends", "mongo", "minio", "workers"];

// Ligações entre grupos no diagrama [origem, destino]
const LIGACOES = [
  ["tu", "nginx"], ["nginx", "frontends"], ["nginx", "backends"],
  ["backends", "mongo"], ["backends", "minio"],
  ["workers", "mongo"], ["workers", "minio"],
];

const atual = { frontend: null, backend: null, componentes: null, semLigacao: false, erroApi: null };
const original = { frontend: null, backend: null };
let temporizador;
let aVerificar = null; // promessa da verificação em curso (evita duas ao mesmo tempo)

// ---------- pedidos ----------

async function frontendAtual() {
  // Pedido sem token ao Nginx: responde a instância do frontend que nos serve ("ok frontend1")
  const r = await fetch("/saude-frontend", { cache: "no-store" });
  if (!r.ok) throw new Error(`Erro ${r.status}`);
  return (await r.text()).trim().split(/\s+/)[1] || "?";
}

function verificar() {
  if (!aVerificar) aVerificar = fazerVerificacao().finally(() => { aVerificar = null; });
  return aVerificar;
}

async function fazerVerificacao() {
  clearTimeout(temporizador);
  if (document.hidden) { temporizador = setTimeout(verificar, INTERVALO); return; }

  const [rf, re] = await Promise.allSettled([frontendAtual(), json("/sistema/estado")]);
  const frontend = rf.status === "fulfilled" ? rf.value : null;
  const estado = re.status === "fulfilled" ? re.value : null;

  if (!frontend && !estado) {
    if (!atual.semLigacao) evento("erro", "Sem resposta do Blue Garden. O Nginx pode estar em baixo (é o único ponto de falha).");
    atual.semLigacao = true;
    $("resumo-estado").textContent = "Sem ligação";
    $("cartao-resumo").className = "arq-cartao mal";
  } else {
    if (atual.semLigacao) evento("ok", "Ligação recuperada.");
    atual.semLigacao = false;
    if (frontend) mudarLigacao("frontend", frontend, estado?.componentes?.frontends);
    if (estado) {
      if (atual.erroApi) evento("ok", "A API voltou a responder.");
      atual.erroApi = null;
      mudarLigacao("backend", estado.instancia, estado.componentes.backends);
      compararComponentes(estado.componentes);
      atual.componentes = estado.componentes;
    } else {
      // Regista o erro só quando muda, para não encher o registo a cada 2 s
      const msg = re.reason?.message || "erro";
      if (msg !== atual.erroApi) {
        evento("erro", /404|Not Found/.test(msg)
          ? "A API não conhece esta página (404): os backends estão com código antigo. Corre docker compose up -d --build."
          : `A API não respondeu (${msg}). O Nginx vai tentar outro backend.`);
      }
      atual.erroApi = msg;
      $("resumo-estado").textContent = "API indisponível";
      $("cartao-resumo").className = "arq-cartao mal";
    }
    desenhar();
  }
  $("ultima-verificacao").textContent = `Última verificação: ${horas(new Date())}`;
  temporizador = setTimeout(verificar, INTERVALO);
}

// ---------- deteção de mudanças ----------

function mudarLigacao(tipo, novo, nosDoGrupo) {
  const antigo = atual[tipo];
  atual[tipo] = novo;
  if (!original[tipo]) original[tipo] = novo;
  if (!antigo || antigo === novo) return;

  const nome = tipo === "frontend" ? "frontend" : "backend (API)";
  const antigoNo = (nosDoGrupo || []).find((n) => n.nome === antigo);
  let motivo;
  if (antigoNo && antigoNo.estado !== "ok") motivo = `o ${antigo} deixou de responder e o Nginx passou-te para o ${novo}`;
  else if (novo === original[tipo]) motivo = `o ${novo} voltou e o Nginx devolveu-te ao teu servidor original`;
  else motivo = `o Nginx reencaminhou a ligação`;
  evento("mudanca", `Mudaste de ${nome}: ${antigo} → ${novo} (${motivo}).`);
  piscar(tipo === "frontend" ? "cartao-frontend" : "cartao-backend");
  piscarNo(novo);
}

function compararComponentes(novos) {
  if (!atual.componentes) {
    evento("info", `A observar o sistema. Estás ligado ao ${atual.frontend || "?"} e ao ${atual.backend || "?"}.`);
    return;
  }
  for (const g of GRUPOS) {
    const antes = new Map((atual.componentes[g] || []).map((n) => [n.nome, n]));
    for (const n of novos[g] || []) {
      const a = antes.get(n.nome);
      if (!a) continue;
      if (a.estado !== n.estado) {
        if (n.estado === "ok") evento("ok", `${n.nome} voltou a funcionar.`);
        else if (n.estado === "em_baixo") evento("erro", `${n.nome} está em baixo.`);
        piscarNo(n.nome);
      } else if (g === "mongo" && n.estado === "ok" && a.detalhe !== n.detalhe && n.detalhe === "primário") {
        evento("mudanca", `Eleição no MongoDB: ${n.nome} é o novo primário.`);
        piscarNo(n.nome);
      }
    }
  }
}

// ---------- desenho ----------

function desenhar() {
  const c = atual.componentes;
  if (c) {
    for (const g of GRUPOS) {
      const el = document.querySelector(`[data-grupo="${g}"] .nos`);
      el.innerHTML = (c[g] || []).map((n) => {
        const meu = (g === "frontends" && n.nome === atual.frontend) || (g === "backends" && n.nome === atual.backend);
        const det = n.estado === "em_baixo" ? (n.detalhe || "em baixo") : n.detalhe;
        // "desconhecido" = o backend não conseguiu saber (ex.: BD indisponível)
        return `<div class="arq-no ${n.estado}${meu ? " meu" : ""}${aPiscar.has(n.nome) ? " mudou" : ""}" data-no="${esc(n.nome)}">
          <i class="ponto ${n.estado}"></i><span class="nome">${esc(n.nome)}</span>
          ${det ? `<span class="detalhe">${esc(det)}</span>` : ""}
          ${meu ? `<span class="marca">estás aqui</span>` : ""}
        </div>`;
      }).join("");
    }
    const nos = GRUPOS.flatMap((g) => c[g] || []);
    const emBaixo = nos.filter((n) => n.estado === "em_baixo");
    const semInfo = nos.filter((n) => n.estado !== "ok" && n.estado !== "em_baixo");
    const partes = [];
    if (emBaixo.length) partes.push(`${emBaixo.length} em baixo: ${emBaixo.map((n) => n.nome).join(", ")}`);
    if (semInfo.length) partes.push(`sem informação: ${semInfo.map((n) => n.nome).join(", ")}`);
    $("resumo-estado").textContent = partes.join(" · ") || "Tudo a funcionar";
    $("cartao-resumo").className = `arq-cartao ${partes.length ? "aviso-estado" : "bem"}`;
  }
  $("ligado-frontend").textContent = atual.frontend || "—";
  $("ligado-backend").textContent = atual.backend || "—";
  desenharLinhas();
}

// Pontos de ligação de um elemento, relativos ao diagrama
function caixa(el, base) {
  const r = el.getBoundingClientRect();
  return { x: r.left - base.left + r.width / 2, topo: r.top - base.top, fundo: r.bottom - base.top };
}

function curva(a, b) {
  // De baixo de a para cima de b (ou ao contrário, se b estiver por cima)
  const [y1, y2] = b.topo >= a.fundo ? [a.fundo, b.topo] : [a.topo, b.fundo];
  const m = (y1 + y2) / 2;
  return `M${a.x},${y1} C${a.x},${m} ${b.x},${m} ${b.x},${y2}`;
}

function desenharLinhas() {
  const d = $("diagrama"), svg = $("linhas");
  const base = d.getBoundingClientRect();
  svg.setAttribute("viewBox", `0 0 ${base.width} ${base.height}`);
  const grupo = (g) => caixa(document.querySelector(`[data-grupo="${g}"]`), base);
  let html = LIGACOES.map(([a, b]) => `<path class="normal" d="${curva(grupo(a), grupo(b))}"/>`).join("");

  // A ligação deste browser: Tu → Nginx → o seu frontend e o seu backend
  const nginx = grupo("nginx");
  html += `<path class="minha" d="${curva(grupo("tu"), nginx)}"/>`;
  for (const [g, nome] of [["frontends", atual.frontend], ["backends", atual.backend]]) {
    const no = nome && document.querySelector(`.arq-no[data-no="${CSS.escape(nome)}"]`);
    // A linha chega ao topo do grupo, por cima do servidor a que estás ligado
    if (no) html += `<path class="minha" d="${curva(nginx, { ...grupo(g), x: caixa(no, base).x })}"/>`;
  }
  svg.innerHTML = html;
}

// ---------- realces e registo ----------

const aPiscar = new Set();
function piscarNo(nome) {
  aPiscar.add(nome);
  setTimeout(() => {
    aPiscar.delete(nome);
    document.querySelector(`.arq-no[data-no="${CSS.escape(nome)}"]`)?.classList.remove("mudou");
  }, 4000);
}
function piscar(id) {
  const el = $(id);
  el.classList.remove("mudou");
  void el.offsetWidth; // reinicia a animação
  el.classList.add("mudou");
}

const horas = (d) => d.toLocaleTimeString("pt-PT", { hour: "2-digit", minute: "2-digit", second: "2-digit" });

function evento(tipo, texto) {
  const li = document.createElement("li");
  li.className = `ev-${tipo}`;
  li.innerHTML = `<time>${horas(new Date())}</time><span>${esc(texto)}</span>`;
  const lista = $("eventos");
  lista.prepend(li);
  while (lista.children.length > 100) lista.lastChild.remove();
  if (tipo === "mudanca") toast(texto);
}

$("limpar-eventos").addEventListener("click", () => { $("eventos").innerHTML = ""; });

$("verificar-agora").addEventListener("click", async (e) => {
  const botao = e.currentTarget;
  botao.disabled = true;
  botao.textContent = "A verificar…";
  await aVerificar;   // se já houver uma verificação a meio, espera que acabe
  await verificar();  // e faz uma nova, já
  botao.disabled = false;
  botao.textContent = "Verificar agora";
  toast(atual.semLigacao ? "Sem ligação ao Blue Garden" :
    `Verificado: frontend ${atual.frontend || "?"}, backend ${atual.backend || "?"}`);
});
new ResizeObserver(desenharLinhas).observe($("diagrama"));
document.addEventListener("visibilitychange", () => { if (!document.hidden) verificar(); });
verificar();
