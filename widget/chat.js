/* atende-site — widget de atendimento. Uma linha no site:
   <script src="https://SEU-DOMINIO/widget/chat.js" async></script>
   Sem credenciais no navegador: a sessão é um par (sessão, token) guardado no localStorage. */
(function () {
  if (window.__atendeSite) return; window.__atendeSite = true;
  var script = document.currentScript || document.querySelector('script[src*="widget/chat.js"]');
  var BASE = (script && script.src) ? script.src.replace(/\/widget\/chat\.js.*$/, '') : '';
  var CHAVE = 'atende-site:' + BASE;
  var css = document.createElement('link'); css.rel = 'stylesheet'; css.href = BASE + '/widget/chat.css'; document.head.appendChild(css);

  function el(tag, cls, texto) { var e = document.createElement(tag); if (cls) e.className = cls; if (texto != null) e.textContent = texto; return e; }
  var raiz = el('div', 'as-raiz');
  var botao = el('button', 'as-botao'); botao.setAttribute('aria-label', 'Abrir atendimento'); botao.textContent = '💬';
  var janela = el('div', 'as-janela'); janela.setAttribute('role', 'dialog'); janela.hidden = true;
  var topo = el('div', 'as-topo'); var titulo = el('b', null, 'Atendimento'); var fechar = el('button', 'as-fechar', '×'); fechar.setAttribute('aria-label', 'Fechar');
  topo.appendChild(titulo); topo.appendChild(fechar);
  var lista = el('div', 'as-lista'); lista.setAttribute('aria-live', 'polite');
  var digitando = el('div', 'as-digitando', 'Procurando no site…'); digitando.hidden = true;
  var form = el('form', 'as-form'); var campo = el('input'); campo.placeholder = 'Escreva sua dúvida'; campo.maxLength = 1000; campo.setAttribute('aria-label', 'Mensagem');
  var enviar = el('button', null, 'Enviar'); form.appendChild(campo); form.appendChild(enviar);
  janela.appendChild(topo); janela.appendChild(lista); janela.appendChild(digitando); janela.appendChild(form);
  raiz.appendChild(janela); raiz.appendChild(botao);
  (document.body ? Promise.resolve() : new Promise(function (r) { document.addEventListener('DOMContentLoaded', r); })).then(function () { document.body.appendChild(raiz); });

  var sessao = null, ultimo = 0, vistos = {}, fonteSSE = null, pendente = false;
  try { sessao = JSON.parse(localStorage.getItem(CHAVE) || 'null'); } catch (e) { sessao = null; }

  function rotulo(autor) { return { cliente: '', ia: 'Assistente', vendedor: 'Atendente', sistema: '' }[autor] || ''; }
  function mostrar(m, fontes) {
    if (m.id && vistos[m.id]) return; if (m.id) { vistos[m.id] = 1; ultimo = Math.max(ultimo, m.id); }
    var b = el('div', 'as-msg as-' + m.autor);
    var r = rotulo(m.autor); if (r) b.appendChild(el('small', null, r));
    b.appendChild(el('p', null, m.texto));
    var urls = {};
    (fontes || []).forEach(function (f) {
      if (!/^https?:\/\//.test(f.url) || urls[f.url]) return; urls[f.url] = 1;   // uma linha por página
      var a = el('a', 'as-fonte', 'Fonte: ' + f.url.replace(/^https?:\/\//, '')); a.href = f.url; a.target = '_blank'; a.rel = 'noopener noreferrer'; b.appendChild(a);
    });
    lista.appendChild(b); lista.scrollTop = lista.scrollHeight;
  }
  function api(caminho, corpo) {
    return fetch(BASE + caminho, corpo ? { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(corpo) } : {})
      .then(function (r) { if (!r.ok) throw r; return r.json(); });
  }
  function q() { return '?sessao=' + encodeURIComponent(sessao.sessao) + '&token=' + encodeURIComponent(sessao.token); }
  function ouvir() {
    if (!window.EventSource || fonteSSE) return;
    fonteSSE = new EventSource(BASE + '/api/chat/eventos' + q() + '&depois=' + ultimo);
    fonteSSE.onmessage = function (e) { var m = JSON.parse(e.data); if (pendente && m.autor === 'ia') return; if (m.autor !== 'cliente') mostrar(m); else { vistos[m.id] = 1; ultimo = Math.max(ultimo, m.id); } };
    fonteSSE.onerror = function () {   // reconexão; se a sessão não existe mais (servidor zerado), abre outra
      fonteSSE.close(); fonteSSE = null;
      api('/api/chat/mensagens' + q() + '&depois=' + ultimo).then(function () { setTimeout(ouvir, 4000); })
        .catch(function (r) {
          if (r && (r.status === 401 || r.status === 403 || r.status === 404)) {
            sessao = null; localStorage.removeItem(CHAVE); lista.textContent = '';
            if (!janela.hidden) iniciar();
          } else setTimeout(ouvir, 4000);   // rede fora: tenta de novo
        });
    };
  }
  function iniciar() {
    if (sessao) {
      return api('/api/chat/mensagens' + q() + '&depois=0').then(function (d) {
        lista.textContent = ''; vistos = {}; ultimo = 0;
        if (sessao.saudacao) mostrar({ autor: 'ia', texto: sessao.saudacao });
        d.mensagens.forEach(function (m) { mostrar(m); }); ouvir();
      }).catch(function () { sessao = null; localStorage.removeItem(CHAVE); return iniciar(); });
    }
    return api('/api/chat/sessao', {}).then(function (d) {
      sessao = d; localStorage.setItem(CHAVE, JSON.stringify(d));
      titulo.textContent = d.titulo || 'Atendimento'; if (d.cor) raiz.style.setProperty('--as-cor', d.cor);
      lista.textContent = ''; mostrar({ autor: 'ia', texto: d.saudacao }); ouvir();
    });
  }
  botao.onclick = function () { janela.hidden = !janela.hidden; if (!janela.hidden) { if (!lista.childNodes.length) iniciar(); campo.focus(); } };
  fechar.onclick = function () { janela.hidden = true; };
  form.onsubmit = function (e) {
    e.preventDefault(); var texto = campo.value.trim(); if (!texto || !sessao) return;
    campo.value = ''; mostrar({ autor: 'cliente', texto: texto }); digitando.hidden = false; enviar.disabled = true; pendente = true;
    api('/api/chat/mensagem', { sessao: sessao.sessao, token: sessao.token, texto: texto }).then(function (d) {
      if (d.resposta) mostrar({ id: d.mensagem_id, autor: 'ia', texto: d.resposta }, d.fontes);
      return api('/api/chat/mensagens' + q() + '&depois=0');
    }).then(function (d) { d.mensagens.forEach(function (m) { vistos[m.id] = 1; ultimo = Math.max(ultimo, m.id); }); })
      .catch(function (r) { mostrar({ autor: 'sistema', texto: r && r.status === 429 ? 'Muitas mensagens seguidas. Aguarde um instante.' : 'Não consegui enviar agora. Tente de novo.' }); })
      .then(function () { digitando.hidden = true; enviar.disabled = false; pendente = false; });
  };
})();
