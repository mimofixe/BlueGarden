// Dá a este browser um identificador aleatório (cookie bg_ligacao). O Nginx usa-o
// para mandar sempre este browser para o mesmo frontend e o mesmo backend; só
// muda quando esse servidor cai. Tem de ser carregado no <head> de todas as páginas.
(function () {
  if (/(?:^|;\s*)bg_ligacao=/.test(document.cookie)) return;
  const id = (self.crypto && crypto.randomUUID) ? crypto.randomUUID()
    : Math.random().toString(36).slice(2) + Date.now().toString(36);
  document.cookie = `bg_ligacao=${id}; path=/; max-age=31536000; SameSite=Strict; Secure`;
})();
