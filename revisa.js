/* Aba "Revisa 30": padrões dos últimos 30 concursos ao lado do acaso, e montagem de jogo com dezenas fixadas. */
(function () {
  const R = { slug: 'megasena', d: {}, fixas: {}, gerado: {}, carregando: false, erro: null };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const p2 = n => String(n).padStart(2, '0');
  const f = (x, d = 2) => typeof x === 'number' ? x.toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const ORDEM = ['megasena', 'lotofacil', 'quina', 'timemania', 'diadesorte', 'lotomania'];

  document.head.insertAdjacentHTML('beforeend', `<style>
  .rv-sec{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:14px;border-top:5px solid var(--c)}
  .rv-sec h3{margin:0 0 6px;font-size:18px}
  .rv-mut{font-size:13px;color:var(--mut)}
  .rv-chips{display:flex;flex-wrap:wrap;gap:6px;margin-bottom:12px}
  .rv-chips button{min-height:40px;border-radius:999px;border:2px solid var(--c);padding:4px 14px;font-weight:700}
  .rv-chips button[aria-pressed=true]{background:var(--c);color:#fff}
  .rv-tbl{width:100%;border-collapse:collapse;font-size:14px}.rv-tbl th,.rv-tbl td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}
  .rv-tbl td.r,.rv-tbl th.r{text-align:right}
  .rv-in{color:#c4170c;font-weight:700}.rv-ok{color:var(--ok);font-weight:700}
  .rv-nums{display:flex;flex-wrap:wrap;gap:6px;margin:6px 0}
  .rv-nums span{display:inline-flex;flex-direction:column;align-items:center;font:700 15px 'JetBrains Mono',monospace;border:1.5px solid var(--c);border-radius:10px;padding:3px 8px;min-width:42px}
  .rv-nums small{font:500 11px Archivo,system-ui;color:var(--mut)}
  .rv-vol{display:grid;grid-template-columns:repeat(auto-fill,minmax(42px,1fr));gap:5px;margin:8px 0}
  .rv-vol button{min-height:40px;padding:0;font:600 14px 'JetBrains Mono',monospace;border-radius:8px;border:1.5px solid color-mix(in srgb,var(--c) 45%,transparent)}
  .rv-vol button[aria-pressed=true]{background:var(--c);color:#fff;border-color:var(--c)}
  .rv-acoes{display:flex;flex-wrap:wrap;gap:8px;margin:8px 0}
  .rv-res .ball.fx{outline:3px solid #111;outline-offset:1px}
  </style>`);

  const est = () => window.App && App.estado && App.estado();
  const cfg = s => (est() && est().config && est().config[s]) || {};

  async function carregar(slug) {
    slug = slug || R.slug; R.carregando = true; R.erro = null;
    try { const r = await fetch('/api/revisa?slug=' + slug); const j = await r.json(); if (!r.ok) throw new Error(j.erro || 'Erro'); R.d[slug] = j; }
    catch (e) { R.erro = e.message; }
    R.carregando = false; if (App.tab() === 'rev') App.render();
  }
  async function gerar() {
    const s = R.slug, fx = [...(R.fixas[s] || [])];
    try {
      const r = await fetch('/api/revisa/gerar', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ slug: s, fixas: fx }) });
      const j = await r.json(); if (!r.ok) throw new Error(j.erro || 'Erro'); R.gerado[s] = j;
    } catch (e) { App.toast(e.message); }
    App.render();
  }

  function html() {
    const S = est(); if (!S) return '<div class="empty">Carregando…</div>';
    const s = R.slug, c = cfg(s), cor = c.cor || '#555', D = R.d[s];
    let h = `<div class="rv-chips">${ORDEM.filter(x => S.config[x]).map(x => `<button type="button" style="--c:${S.config[x].cor}" aria-pressed="${x === s}" data-rv-slug="${x}">${esc(S.config[x].nome)}</button>`).join('')}</div>`;
    h += `<div class="rv-sec" style="--c:${cor}"><h3>Revisa 30 · ${esc(c.nome || '')}</h3><div class="rv-mut">O que aconteceu nos últimos 30 concursos, sempre ao lado do que o puro acaso daria. Cada sorteio é independente: nada aqui muda a chance do próximo. Os jogos montados aqui ficam marcados e o <b>Pós-sorteio</b> mede, separado, se eles acertam mais que o acaso.</div></div>`;
    if (R.erro) h += `<div class="alert err">${esc(R.erro)}</div>`;
    if (!D) { if (!R.carregando) carregar(s); return h + '<div class="empty">Carregando…</div>'; }
    const A = D.analise; if (!A) return h + '<div class="empty">Ainda não há resultados suficientes desta loteria.</div>';

    // padrões
    h += `<div class="rv-sec" style="--c:${cor}"><h3>Padrões dos concursos ${A.de} a ${A.ate} (${A.n})</h3><div style="overflow-x:auto"><table class="rv-tbl"><tr><th>Padrão</th><th class="r">Observado</th><th class="r">Esperado pelo acaso</th><th>Veredito</th></tr>` +
      A.padroes.map(p => `<tr><td><b>${esc(p.nome)}</b><div class="rv-mut">${esc(p.explica)}</div></td><td class="r">${f(p.obs, p.unidade === 'média' ? 1 : 2)} <small class="rv-mut">${esc(p.unidade)}</small></td><td class="r">${f(p.esp, p.unidade === 'média' ? 1 : 2)}</td><td class="${p.veredito === 'incomum' ? 'rv-in' : 'rv-ok'}">${esc(p.veredito)}</td></tr>`).join('') +
      `<tr><td><b>frequência das dezenas</b><div class="rv-mut">se alguma dezena saiu mais ou menos do que o acaso explica</div></td><td class="r" colspan="2">p = ${f(A.frequencia.p, 3)}</td><td class="${A.frequencia.veredito === 'incomum' ? 'rv-in' : 'rv-ok'}">${esc(A.frequencia.veredito)}</td></tr></table></div>
      <div class="rv-mut" style="margin-top:6px">"Incomum" só com p &lt; ${f(A.alfa, 4)} (0,05 ÷ ${A.testes} testes). Em 30 concursos, a maioria dos "padrões" que saltam aos olhos é variação normal do acaso.</div>
      <div style="margin-top:8px;padding:8px 10px;border-radius:10px;background:color-mix(in srgb,var(--c) 8%,transparent)"><b>Números de calendário:</b> ${esc(A.lacunas)}</div></div>`;

    // mais / menos / repetidas
    const chips = (lista, rot) => `<div class="rv-nums">${lista.map(x => `<span>${p2(x.n)}<small>${x.vezes}${rot}</small></span>`).join('')}</div>`;
    h += `<div class="rv-sec" style="--c:${cor}"><h3>De um concurso para o outro</h3>
      <div><b>Mais sorteadas</b> <span class="rv-mut">(o acaso dá em média ${f(A.esperado_por_dezena, 1)} vezes por dezena em ${A.n} concursos)</span></div>${chips(A.mais, 'x')}
      <div><b>Menos sorteadas</b></div>${chips(A.menos, 'x')}
      <div><b>Que mais repetiram de um concurso para o seguinte</b></div>${A.repetidas_quais.length ? chips(A.repetidas_quais, 'x') : '<div class="rv-mut">nenhuma</div>'}
      <div><b>Último resultado (${A.ultimo.concurso})</b></div><div class="rv-nums">${A.ultimo.dezenas.map(x => `<span>${p2(x)}</span>`).join('')}</div></div>`;

    // montar jogo
    const fx = R.fixas[s] || new Set(), max = (c.aposta || 6) - 1, g = R.gerado[s];
    const nums = []; for (let x = c.lo; x <= c.hi; x++) nums.push(x);
    h += `<div class="rv-sec" style="--c:${cor}"><h3>Montar jogo para o concurso ${D.proximo || ''}</h3>
      <div class="rv-mut">Toque nas dezenas que quer garantir (até ${max}); o motor completa o resto do jogo de ${c.aposta || ''} dezenas, mantendo o equilíbrio.</div>
      <div class="rv-acoes"><button type="button" data-rv-atalho="mais">Fixar as 3 mais sorteadas</button><button type="button" data-rv-atalho="rep">Fixar 2 do último resultado</button><button type="button" data-rv-atalho="limpa">Limpar</button></div>
      <div class="rv-vol">${nums.map(x => `<button type="button" aria-pressed="${fx.has(x)}" data-rv-n="${x}">${p2(x)}</button>`).join('')}</div>
      <div class="rv-mut">${fx.size} fixada(s): ${[...fx].sort((a, b) => a - b).map(p2).join(' ') || 'nenhuma'}</div>
      <div class="rv-acoes"><button type="button" class="pri" id="rvGera">${g ? 'Gerar outro' : 'Completar com o motor'}</button></div>`;
    if (g && g.sugestao) {
      const sg = g.sugestao, fset = new Set(sg.fixas || []);
      h += `<div class="rv-res"><div class="balls" style="--c:${cor};margin:8px 0">${sg.dezenas.map(x => `<span class="ball${fset.has(x) ? ' hit fx' : ''}">${p2(x)}</span>`).join('')}</div>
        <div class="rv-mut">Contorno preto = fixadas por você · as outras vieram do motor${g.popularidade ? ` · popularidade ${esc(g.popularidade.nivel)} (${g.popularidade.indice})` : ''}${sg.extra ? ` · ${c.extra === 'mes' ? 'Mês' : 'Time'}: ${esc(sg.extra)}` : ''}</div>
        <div class="rv-acoes"><button type="button" class="pri" id="rvCad">Cadastrar para o concurso ${sg.concurso}</button></div></div>`;
    }
    return h + '</div>';
  }

  function clique(e) {
    const b = e.target.closest('button'); if (!b) return false;
    const s = R.slug, c = cfg(s), D = R.d[s], d = b.dataset;
    if (d.rvSlug) { R.slug = d.rvSlug; if (!R.d[R.slug]) carregar(R.slug); App.render(); return true; }
    const fx = R.fixas[s] || (R.fixas[s] = new Set()), max = (c.aposta || 6) - 1;
    if (d.rvN) { const n = +d.rvN; if (fx.has(n)) fx.delete(n); else if (fx.size < max) fx.add(n); else App.toast(`No máximo ${max} fixadas; o motor precisa escolher ao menos 1.`); delete R.gerado[s]; App.render(); return true; }
    if (d.rvAtalho && D && D.analise) {
      if (d.rvAtalho === 'limpa') fx.clear();
      else (d.rvAtalho === 'mais' ? D.analise.mais.slice(0, 3).map(x => x.n) : D.analise.ultimo.dezenas.slice(0, 2)).forEach(n => { if (fx.size < max) fx.add(n); });
      delete R.gerado[s]; App.render(); return true;
    }
    if (b.id === 'rvGera') { gerar(); return true; }
    if (b.id === 'rvCad') {
      const sg = R.gerado[s] && R.gerado[s].sugestao; if (!sg) return true;
      const extra = c.extra === 'time' ? (D.ultimo_extra || sg.extra) : sg.extra;
      App.acao('/api/jogos', { slug: s, dezenas: sg.dezenas, concurso: sg.concurso, extra, nome: 'Revisa 30', modelo: 'revisa30-v1', fixas: sg.fixas || [] })
        .then(ok => { if (ok) { delete R.gerado[s]; App.render(); } });
      return true;
    }
    return false;
  }

  window.Revisa = { html, clique, carregar };
})();
