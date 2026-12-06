/* Inteligência Estatística — tela estilo terminal de análise. Carregado pelo ui.html. */
window.Intel = (() => {
  let fixo = null, D = null, sel = { slug: 'megasena', janela: '1000', sims: '10000', semente: '', tempo: '600' }, hist = 'chi', timer = null, sig = '';
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const f = (x, d = 3) => (typeof x === 'number' && isFinite(x)) ? x.toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const fp = p => typeof p !== 'number' ? '—' : p < 0.0001 ? '< 0,0001' : f(p, p < 0.01 ? 4 : 3);
  const mil = n => typeof n === 'number' ? n.toLocaleString('pt-BR') : '—';
  const CL = { normal: ['#3ddc84', 'Normal'], observacao: ['#f5b942', 'Observação'], investigacao: ['#ff8a3d', 'Investigação'],
    confirmacao: ['#ff6b5b', 'Confirmação independente'], normalizacao: ['#5aa9ff', 'Normalização (não reproduzido)'], sem_analise: ['#7f9a8c', 'Sem análise'],
    compativel: ['#3ddc84', 'Normal'], insuficiente: ['#f5b942', 'Observação'], divergencia: ['#ff8a3d', 'Investigação'], anormalidade: ['#ff8a3d', 'Investigação'] };
  const EST = [['normal', 'Normal', 'compatível com o acaso'], ['observacao', 'Observação', 'pequeno desvio estatístico'], ['investigacao', 'Investigação', 'desvio significativo a examinar'],
    ['confirmacao', 'Confirmação independente', 'confirmado em concursos posteriores'], ['normalizacao', 'Normalização', 'desvio não se repetiu em dados novos (não prova ausência)']];
  const ST = { investigacao: ['#ff8a3d', 'Em investigação'], confirmada: ['#ff6b5b', 'Confirmada em dados independentes'], normalizada: ['#5aa9ff', 'Normalizada: não reproduzida em dados novos'], erro_modelo: ['#9aa7b0', 'Encerrada por erro de modelo'] };
  const cp = p => p < 0.025 ? '#ff6b5b' : p < 0.05 ? '#f5b942' : '#3ddc84';
  const tp = p => p < 0.05 ? 'desvio (veja a decisão por família)' : 'compatível com o acaso';

  async function carregar(forcar) {
    try {
      const r = await fetch('/api/intel?slug=' + encodeURIComponent(sel.slug)); const n = await r.json();
      const s = JSON.stringify([n.rodando, n.progresso, n.fila, n.erro, n.historico_download, n.base, n.atual && n.atual.id, n.historico.length]);
      if (fixo && D && D.atual && D.atual.id === fixo && n.atual && n.atual.id !== fixo && !forcar) n.atual = D.atual; else fixo = null;
      D = n; if (forcar || s !== sig) { sig = s; window.App && window.App.render(); }
    } catch (e) { }
    clearTimeout(timer); timer = setTimeout(() => window.App && window.App.tab() === 'intel' && carregar(), D && (D.rodando || D.historico_download || D.fila.length) ? 1500 : 15000);
  }
  async function post(path, body) {
    const r = await fetch(path, { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const j = await r.json(); window.App && window.App.toast(j.erro || j.msg || 'OK'); setTimeout(() => carregar(true), 300);
  }

  /* ---------------- gráficos SVG ---------------- */
  const W = 640, H = 260, P = { l: 52, r: 14, t: 14, b: 34 };
  const sx = (v, a, b) => P.l + (v - a) / ((b - a) || 1) * (W - P.l - P.r);
  const sy = (v, a, b) => H - P.b - (v - a) / ((b - a) || 1) * (H - P.t - P.b);
  function eixos(x0, x1, y0, y1, fx = v => f(v, 0), fy = v => f(v, 2), nx = 5, ny = 4) {
    let s = `<rect x="${P.l}" y="${P.t}" width="${W - P.l - P.r}" height="${H - P.t - P.b}" fill="none" stroke="#22332c"/>`;
    for (let i = 0; i <= ny; i++) { const v = y0 + (y1 - y0) * i / ny, y = sy(v, y0, y1); s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y}" y2="${y}" stroke="#1a2823"/><text x="${P.l - 6}" y="${y + 4}" text-anchor="end">${fy(v)}</text>`; }
    for (let i = 0; i <= nx; i++) { const v = x0 + (x1 - x0) * i / nx, x = sx(v, x0, x1); s += `<text x="${x}" y="${H - P.b + 16}" text-anchor="${i === nx ? 'end' : i === 0 ? 'start' : 'middle'}">${fx(v)}</text>`; }
    return s;
  }
  const svg = (inner, h = H) => `<div class="ig-fig"><svg viewBox="0 0 ${W} ${h}" role="img">${inner}</svg></div>`;
  const leg = items => `<div class="ig-leg">${items.map(([c, t, tr]) => `<span><i style="background:${c};${tr ? 'height:2px' : ''}"></i>${t}</span>`).join('')}</div>`;
  const rod = (a, met) => `<div class="ig-met"><b>Metodologia:</b> ${met}<br><b>Período:</b> concursos ${a.de_concurso}–${a.ate_concurso} · <b>n</b> = ${mil(a.concursos_usados)} concursos reais${a.mc ? ` · ${mil(a.mc.simulacoes_feitas)} simulações` : ''}</div>`;

  function gFreq(a) {
    const c = a.qui.categorias, n = c.length, ymax = Math.max(...c.map(x => x.ic95[1]), ...c.map(x => x.obs)) * 1.05, ymin = Math.min(0, ...c.map(x => x.ic95[0]));
    const bw = (W - P.l - P.r) / n;
    let s = eixos(0, n, ymin, ymax, v => '', v => f(v, 0));
    c.forEach((x, i) => {
      const X = P.l + i * bw, yb = sy(x.obs, ymin, ymax), y0 = sy(0, ymin, ymax), col = x.p_fdr < 0.05 ? '#ff6b5b' : Math.abs(x.z) > 1.96 ? '#f5b942' : '#3ddc84';
      s += `<rect x="${X + bw * .15}" y="${Math.min(yb, y0)}" width="${bw * .7}" height="${Math.abs(y0 - yb)}" fill="${col}" opacity=".75"><title>${esc(x.rotulo)}: ${x.obs} (esperado ${f(x.esp, 1)}, z ${f(x.z, 2)})</title></rect>`;
      s += `<line x1="${X + bw / 2}" x2="${X + bw / 2}" y1="${sy(x.ic95[0], ymin, ymax)}" y2="${sy(x.ic95[1], ymin, ymax)}" stroke="#d7e6dd" stroke-width="1" opacity=".55"/>`;
      if (n <= 31 || i % Math.ceil(n / 25) === 0) s += `<text x="${X + bw / 2}" y="${H - P.b + 14}" text-anchor="middle" font-size="${n > 60 ? 8 : 10}">${esc(x.rotulo.replace('pos', 'p'))}</text>`;
    });
    const ye = sy(c[0].esp, ymin, ymax); s += `<line x1="${P.l}" x2="${W - P.r}" y1="${ye}" y2="${ye}" stroke="#5aa9ff" stroke-width="2" stroke-dasharray="6 4"/>`;
    return svg(s) + leg([['#3ddc84', 'Observada (dentro do esperado)'], ['#f5b942', '|z| > 1,96'], ['#ff6b5b', 'fora após FDR'], ['#5aa9ff', 'Teórica', 1], ['#d7e6dd', 'IC 95% (Wilson)', 1]])
      + rod(a, `contagem de cada ${a.modo === 'digitos' ? 'dígito por posição' : 'número'} no período versus a esperada (n·K/U). Barras de erro: intervalo de confiança de Wilson a 95%.`);
  }
  function linhas(a, pts, ykeys, cores, banda, ref, fmt = v => f(v, 0)) {
    const xs = pts.map(p => p.i), x0 = xs[0], x1 = xs[xs.length - 1];
    let vals = []; pts.forEach(p => ykeys.forEach(k => vals.push(p[k]))); if (banda) pts.forEach(p => vals.push(p.lo, p.hi)); if (ref != null) vals.push(ref);
    vals = vals.filter(v => v != null && isFinite(v)); let y0 = Math.min(...vals), y1 = Math.max(...vals); const pad = (y1 - y0) * .08 || 1; y0 -= pad; y1 += pad;
    let s = eixos(x0, x1, y0, y1, v => f(v, 0), fmt);
    if (banda) s += `<path d="M${pts.map(p => `${sx(p.i, x0, x1)},${sy(p.hi, y0, y1)}`).join('L')}L${[...pts].reverse().map(p => `${sx(p.i, x0, x1)},${sy(p.lo, y0, y1)}`).join('L')}Z" fill="#5aa9ff" opacity=".13"/>`;
    if (ref != null) s += `<line x1="${P.l}" x2="${W - P.r}" y1="${sy(ref, y0, y1)}" y2="${sy(ref, y0, y1)}" stroke="#5aa9ff" stroke-dasharray="6 4" stroke-width="1.5"/>`;
    ykeys.forEach((k, j) => s += `<polyline fill="none" stroke="${cores[j]}" stroke-width="2" points="${pts.map(p => `${sx(p.i, x0, x1)},${sy(p[k], y0, y1)}`).join(' ')}"/>`);
    return svg(s);
  }
  function gMedias(a) {
    const g = a.graficos.medias_moveis, pts = g.pontos.map(p => ({ i: p.i, m: p.m, lo: g.teorica - g.banda, hi: g.teorica + g.banda }));
    if (pts.length < 2) return '<div class="ig-vazio">Poucos concursos para a média móvel.</div>';
    return linhas(a, pts, ['m'], ['#3ddc84'], true, g.teorica) + leg([['#3ddc84', `Média móvel (${g.janela} concursos)`, 1], ['#5aa9ff', 'Média teórica', 1], ['rgba(90,169,255,.35)', 'Faixa 95% esperada']])
      + rod(a, `média móvel da ${esc(a.graficos.serie_nome)} em janelas de ${g.janela} concursos; faixa = média teórica ± 1,96·σ/√${g.janela}. Eixo x: ordem do concurso no período.`);
  }
  function gConv(a) {
    const g = a.graficos.convergencia, pts = g.pontos.slice(Math.min(4, g.pontos.length - 2));
    return linhas(a, pts, ['m'], ['#f5b942'], true, g.teorica) + leg([['#f5b942', 'Média acumulada observada', 1], ['#5aa9ff', 'Média teórica', 1], ['rgba(90,169,255,.35)', 'Funil 95% (±1,96·σ/√t)']])
      + rod(a, `média acumulada da ${esc(a.graficos.serie_nome)} concurso a concurso. Pela Lei dos Grandes Números ela deve convergir para a média teórica e ficar dentro do funil na maior parte do tempo.`);
  }
  function gHist(a) {
    const h = a.mc.histogramas[hist], nb = h.contagens.length, mx = Math.max(...h.contagens), x0 = h.inicio, x1 = h.inicio + h.largura * nb;
    let s = eixos(x0, x1, 0, mx, v => f(v, hist === 'chi' ? 0 : 2), v => mil(Math.round(v)));
    h.contagens.forEach((c, i) => { const X = sx(x0 + i * h.largura, x0, x1), X2 = sx(x0 + (i + 1) * h.largura, x0, x1); s += `<rect x="${X}" y="${sy(c, 0, mx)}" width="${Math.max(1, X2 - X - 1)}" height="${sy(0, 0, mx) - sy(c, 0, mx)}" fill="#5aa9ff" opacity=".7"/>`; });
    const xo = sx(h.observado, x0, x1); s += `<line x1="${xo}" x2="${xo}" y1="${P.t}" y2="${H - P.b}" stroke="#ff6b5b" stroke-width="2.5"/><text x="${xo > W - 130 ? xo - 6 : xo + 6}" y="${P.t + 14}" text-anchor="${xo > W - 130 ? 'end' : 'start'}" fill="#ff6b5b">real: ${f(h.observado, hist === 'chi' ? 1 : 3)}</text>`;
    const nomes = { chi: 'Qui-quadrado', r1: 'Autocorrelação lag 1', rep: 'Repetição média' }, t = a.mc.testes.find(x => x.id === hist);
    return `<div class="ig-tog">${Object.entries(nomes).map(([k, v]) => `<button type="button" data-ig-hist="${k}" aria-pressed="${hist === k}">${v}</button>`).join('')}</div>`
      + svg(s) + leg([['#5aa9ff', `Distribuição simulada (${mil(a.mc.simulacoes_feitas)} séries)`], ['#ff6b5b', 'Valor real', 1]])
      + rod(a, `séries de ${mil(a.concursos_usados)} concursos simuladas sob sorteio honesto (semente ${a.mc.semente}). p empírico = (nº de simulações tão ou mais extremas + 1)/(N + 1) = ${fp(t.p)}.`);
  }
  function gMapa(a) {
    const g = a.graficos.mapa_calor, U = g.rotulos.length, B = g.blocos, cw = (W - 60) / U, ch = Math.min(22, 200 / B), h = B * ch + 40;
    const cor = z => { const t = Math.max(-3, Math.min(3, z)) / 3; return t >= 0 ? `rgba(255,107,91,${t})` : `rgba(90,169,255,${-t})`; };
    let s = '';
    g.z.forEach((row, b) => { s += `<text x="54" y="${14 + b * ch + ch * .7}" text-anchor="end" font-size="10">B${b + 1}</text>`; row.forEach((z, i) => s += `<rect x="${58 + i * cw}" y="${14 + b * ch}" width="${Math.max(1, cw - .5)}" height="${ch - 1}" fill="${cor(z)}" stroke="#16231e" stroke-width=".3"><title>${esc(g.rotulos[i])} · bloco ${b + 1}: z ${f(z, 2)}</title></rect>`); });
    for (let i = 0; i < U; i += Math.ceil(U / 20)) s += `<text x="${58 + i * cw + cw / 2}" y="${14 + B * ch + 14}" text-anchor="middle" font-size="9">${esc(g.rotulos[i].replace('pos', 'p'))}</text>`;
    return svg(s, h) + leg([['rgba(255,107,91,.9)', 'Saiu mais que o esperado (z > 0)'], ['rgba(90,169,255,.9)', 'Saiu menos (z < 0)']])
      + rod(a, `o período foi dividido em ${B} blocos de ~${f(g.concursos_por_bloco, 0)} concursos (B1 = mais antigo). Cada célula é o z da frequência no bloco; cor saturada = |z| ≥ 3.`);
  }
  function gFac(a) {
    const r = a.auto.fac, L = r.length, m = Math.max(a.auto.banda95 * 1.6, ...r.map(Math.abs)) * 1.1;
    let s = eixos(0.5, L + .5, -m, m, v => '', v => f(v, 2)); const bw = (W - P.l - P.r) / L;
    const yb = sy(a.auto.banda95, -m, m), yb2 = sy(-a.auto.banda95, -m, m); s += `<rect x="${P.l}" y="${yb}" width="${W - P.l - P.r}" height="${yb2 - yb}" fill="#5aa9ff" opacity=".12"/>`;
    r.forEach((v, i) => { const X = P.l + i * bw + bw * .25, y0 = sy(0, -m, m), y = sy(v, -m, m); s += `<rect x="${X}" y="${Math.min(y, y0)}" width="${bw * .5}" height="${Math.abs(y - y0)}" fill="${Math.abs(v) > a.auto.banda95 ? '#f5b942' : '#3ddc84'}"/><text x="${X + bw * .25}" y="${H - P.b + 14}" text-anchor="middle" font-size="10">${i + 1}</text>`; });
    return svg(s) + leg([['#3ddc84', 'Autocorrelação no lag k'], ['#f5b942', 'Fora da faixa 95%'], ['rgba(90,169,255,.35)', `Faixa ±1,96/√n = ±${f(a.auto.banda95, 3)}`]])
      + rod(a, `função de autocorrelação (FAC) da ${esc(a.graficos.serie_nome)} nos lags 1 a ${L}. Ljung-Box Q = ${f(a.auto.ljung_box, 2)}, p = ${fp(a.auto.p_ljung_box)}. Cerca de 1 em cada 20 lags sai da faixa por acaso.`);
  }
  function gPevol(a) {
    const h = [...D.historico].reverse().slice(-60); if (h.length < 2) return '<div class="ig-vazio">A evolução aparece a partir da 2ª análise desta modalidade. Cada concurso novo gera uma análise automática.</div>';
    const pts = h.map((r, i) => ({ i: i + 1, a: r.p_qui, b: r.p_auto, c: r.p_mc }));
    let s = eixos(1, pts.length, 0, 1, v => '', v => f(v, 2)); const y5 = sy(.05, 0, 1);
    s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y5}" y2="${y5}" stroke="#ff6b5b" stroke-dasharray="4 4"/><text x="${W - P.r - 4}" y="${y5 - 4}" text-anchor="end" fill="#ff6b5b">0,05</text>`;
    [['a', '#3ddc84'], ['b', '#f5b942'], ['c', '#5aa9ff']].forEach(([k, c]) => s += `<polyline fill="none" stroke="${c}" stroke-width="2" points="${pts.map(p => `${sx(p.i, 1, pts.length)},${sy(p[k], 0, 1)}`).join(' ')}"/>`);
    return svg(s) + leg([['#3ddc84', 'p Qui-quadrado', 1], ['#f5b942', 'p Autocorrelação', 1], ['#5aa9ff', 'p Monte Carlo', 1]])
      + `<div class="ig-met"><b>Metodologia:</b> valor-p de cada motor nas últimas ${h.length} análises desta modalidade (da mais antiga à mais recente: concurso ${h[0].ate} até ${h[h.length - 1].ate}). Sob o acaso, os p oscilam livremente entre 0 e 1. Atenção: análises seguidas compartilham quase todos os concursos (a janela muda 1 por vez), então linhas parecidas não são confirmações independentes.</div>`;
  }
  function gTam(a) {
    const t = a.graficos.tamanhos_amostra; if (!t.length) return '<div class="ig-vazio">Sem dados.</div>';
    const gw = (W - P.l - P.r) / t.length; let s = eixos(0, t.length, 0, 1, v => '', v => f(v, 2)); const y5 = sy(.05, 0, 1);
    t.forEach((o, i) => { [['p_qui', '#3ddc84'], ['p_ljung_box', '#f5b942'], ['p_repeticao', '#5aa9ff']].forEach(([k, c], j) => { const X = P.l + i * gw + gw * .15 + j * gw * .23; s += `<rect x="${X}" y="${sy(o[k], 0, 1)}" width="${gw * .2}" height="${sy(0, 0, 1) - sy(o[k], 0, 1)}" fill="${c}"/>`; }); s += `<text x="${P.l + i * gw + gw / 2}" y="${H - P.b + 16}" text-anchor="middle">n=${mil(o.n)}</text>`; });
    s += `<line x1="${P.l}" x2="${W - P.r}" y1="${y5}" y2="${y5}" stroke="#ff6b5b" stroke-dasharray="4 4"/>`;
    return svg(s) + leg([['#3ddc84', 'p Qui-quadrado'], ['#f5b942', 'p Ljung-Box'], ['#5aa9ff', 'p Repetição'], ['#ff6b5b', 'α = 0,05', 1]])
      + rod(a, 'os mesmos testes analíticos aplicados aos últimos 10, 50, 100, 250, 500 e 1.000 concursos (quando disponíveis). Amostras maiores detectam desvios menores; resultados que só aparecem em amostras pequenas costumam ser ruído.');
  }
  function gIC(a) {
    const t = a.mc.testes, rowH = 34, h = t.length * rowH + 50; let s = '';
    const X = v => 250 + v * (W - 272), curto = { chi: 'Qui-quadrado', maxz: 'Maior desvio |z|', r1: 'Autocorr. lag 1', q: 'Ljung-Box', rep: 'Repetição' };
    [0, .05, .25, .5, .75, 1].forEach(v => s += `<line x1="${X(v)}" x2="${X(v)}" y1="10" y2="${h - 30}" stroke="${v === .05 ? '#ff6b5b' : '#1a2823'}" ${v === .05 ? 'stroke-dasharray="4 4"' : ''}/>${v === .05 ? '' : `<text x="${X(v)}" y="${h - 14}" text-anchor="${v === 1 ? 'end' : 'middle'}">${f(v, 2)}</text>`}`);
    t.forEach((x, i) => { const y = 24 + i * rowH; s += `<text x="240" y="${y + 4}" text-anchor="end">${esc(curto[x.id] || x.nome)} · p ${fp(x.p)}</text><line x1="${X(x.ic95_p[0])}" x2="${X(x.ic95_p[1])}" y1="${y}" y2="${y}" stroke="#d7e6dd" stroke-width="3"/><circle cx="${X(x.p)}" cy="${y}" r="5" fill="${cp(x.p)}"/>`; });
    return svg(s, h) + leg([['#3ddc84', 'p empírico'], ['#d7e6dd', 'IC 95% do p (Wilson)', 1], ['#ff6b5b', 'α = 0,05', 1]])
      + rod(a, `incerteza do p de cada teste do Monte Carlo por usar um número finito de simulações. Mais simulações = intervalo mais estreito. Semente ${a.mc.semente}.`);
  }

  /* ---------------- tela ---------------- */
  function html() {
    if (!D) { carregar(true); return '<div class="ig"><div class="ig-vazio">Carregando a Inteligência Estatística…</div></div>'; }
    const M = D.modalidades, a = D.atual, cor = M[sel.slug].cor, run = D.rodando, pr = D.progresso, hd = D.historico_download;
    let h = `<div class="ig" style="--ac:${cor}">
    <div class="ig-top"><div><div class="ig-k">INTELIGÊNCIA ESTATÍSTICA</div><div class="ig-sub">Auditoria da aleatoriedade dos sorteios · não é previsão</div></div>
      <div class="ig-sub">Última atualização dos resultados: ${esc((window.App && window.App.ultima()) || '—')} · motor de simulação: ${D.numpy ? 'numpy (rápido)' : 'Python puro (mais lento; instale numpy para acelerar)'}</div></div>
    <div class="ig-chips">${Object.entries(M).map(([s, m]) => `<button type="button" data-ig-slug="${s}" aria-pressed="${s === sel.slug}" style="--c:${m.cor}">${esc(m.nome)}</button>`).join('')}</div>
    <div class="ig-ctl">
      <label>Período<select data-ig-k="janela">${[['10', 'Últimos 10'], ['50', 'Últimos 50'], ['100', 'Últimos 100'], ['250', 'Últimos 250'], ['500', 'Últimos 500'], ['1000', 'Últimos 1.000 (padrão)'], ['completo', 'Histórico completo']].map(([v, t]) => `<option value="${v}" ${sel.janela === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <label>Simulações<select data-ig-k="sims">${[['10000', '10 mil'], ['100000', '100 mil'], ['1000000', '1 milhão']].map(([v, t]) => `<option value="${v}" ${sel.sims === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <label>Tempo máximo<select data-ig-k="tempo">${[['120', '2 min'], ['600', '10 min'], ['1800', '30 min'], ['3600', '1 hora']].map(([v, t]) => `<option value="${v}" ${sel.tempo === v ? 'selected' : ''}>${t}</option>`).join('')}</select></label>
      <label>Semente<input data-ig-k="semente" inputmode="numeric" placeholder="aleatória" value="${esc(sel.semente)}"></label>
      <button type="button" class="ig-go" data-ig-run ${run ? 'disabled' : ''}>Rodar análise</button>
      ${run || hd ? '<button type="button" data-ig-stop>Parar</button>' : ''}
    </div>`;
    if (run) h += `<div class="ig-prog"><div style="width:${pr[1] ? Math.min(100, pr[0] / pr[1] * 100) : 3}%"></div><span>Rodando: ${esc(run)} · ${mil(pr[0])} de ${mil(pr[1])} simulações</span></div>`;
    if (D.fila.length) h += `<div class="ig-sub">Na fila: ${D.fila.map(esc).join(' · ')}</div>`;
    if (D.erro) h += `<div class="ig-err">${esc(D.erro)}</div>`;
    const b = D.base;
    h += `<div class="ig-grid4">
      <div class="ig-kpi"><span>Base histórica</span><b>${mil(b.guardados)}</b><small>concursos guardados${b.primeiro ? ` (${b.primeiro}–${b.ultimo})` : ''}</small></div>
      <div class="ig-kpi"><span>Na análise</span><b>${mil(a ? a.concursos_usados : b.na_analise)}</b><small>janela rolante de até ${mil(D.janela_max)}: entra o novo, sai o mais antigo</small></div>
      <div class="ig-kpi"><span>Monte Carlo</span><b>${a ? mil(a.mc.simulacoes_feitas) : '—'}</b><small>${a ? `séries simuladas · semente ${a.mc.semente}${a.mc.interrompido_por_tempo ? ' · parou pelo tempo' : ''}` : 'simulações'}</small></div>
      <div class="ig-kpi"><span>Validação</span><b>${a ? mil(a.validacao.validos) : '—'}</b><small>${a ? `válidos · ${a.validacao.invalidos.length} inválidos · ${a.validacao.duplicados.length} duplicados · ${mil(a.validacao.ausentes)} ausentes` : 'concursos válidos'}</small></div>
    </div>`;
    h += `<div class="ig-row"><span class="ig-sub">${b.guardados < 1000 ? `Para analisar mais concursos de uma vez, baixe o histórico oficial (até 1.000 concursos; leva alguns minutos e não apaga nada).` : 'Base com 1.000 ou mais concursos: a análise usa sempre os 1.000 mais recentes.'}</span>
      ${b.guardados < 1000 ? `<button type="button" data-ig-hist-dl ${hd ? 'disabled' : ''}>Baixar histórico (até 1.000)</button>` : ''}
      ${a && a.validacao.ausentes ? `<button type="button" data-ig-lacunas ${hd ? 'disabled' : ''}>Completar ${mil(a.validacao.ausentes)} ausentes</button>` : ''}</div>`;
    const fd = D.falhas_download;
    if (fd && fd.quantidade) h += `<div class="ig-pan" style="border-color:#f5b942"><div class="ig-h2">Último download (${esc(fd.em.slice(0, 16))}): ${mil(fd.baixados)} baixados · ${mil(fd.quantidade)} não encontrados</div><div class="ig-note" style="border:0;margin:0;padding:0">Cada um foi tentado duas vezes. Motivo informado pela fonte:<br>${fd.concursos.slice(0, 20).map(([c, m]) => `concurso ${c}: ${esc(m)}`).join('<br>')}${fd.quantidade > 20 ? '<br>…' : ''}<br>Se o motivo for “sem resposta” ou erro de conexão, tente de novo mais tarde. Se a fonte responde mas sem números, o concurso pode não existir ou não ter sido publicado na API.</div></div>`;
    else if (fd && fd.baixados) h += `<div class="ig-sub">Último download (${esc(fd.em.slice(0, 16))}): ${mil(fd.baixados)} concursos baixados, nenhuma falha.</div>`;
    if (hd) h += `<div class="ig-prog"><div style="width:${hd.total ? hd.feitos / hd.total * 100 : 2}%"></div><span>Baixando ${esc(hd.nome)}: ${mil(hd.feitos)} de ${mil(hd.total)} concursos</span></div>`;
    if (!a) return h + `<div class="ig-vazio">Nenhuma análise de ${esc(M[sel.slug].nome)} ainda. Clique em <b>Rodar análise</b>${b.guardados < 10 ? ' (são necessários pelo menos 10 concursos guardados)' : ''}.</div></div>`;

    if (a.modelo_antigo) h += `<div class="ig-err">Você está vendo uma análise feita com o <b>modelo antigo da Federal</b> (v1), que foi corrigido. Os resultados de frequência e autocorrelação desta análise não são válidos; ela fica guardada só para comparação.</div>`;
    if (a.modelo) h += `<div class="ig-pan" style="border-color:#5aa9ff"><div class="ig-h2">Modelo da Federal: só os 3 últimos algarismos</div><div class="ig-note" style="border:0;margin:0;padding:0">${esc(a.modelo.motivo)}<br>Posições analisadas: <b>${a.modelo.posicoes_analisadas.join(', ')}</b> · fora dos testes: ${esc(a.modelo.excluidas)} · série da autocorrelação: ${esc(a.modelo.serie)}.</div></div>`;
    const cf = D.comparacao_federal;
    if (cf && cf.antes) {
      const A = cf.antes, B = cf.depois || {}, fx = (x, fn) => x === undefined || x === null ? '<span class="ig-sub">aguardando</span>' : fn(x);
      const nm = x => (CL[x] || ST[x] || [0, x])[1];
      const lin = [['Qui-quadrado', 'qui', x => f(x, 1)], ['Graus de liberdade', 'gl', x => x], ['p do qui-quadrado', 'p_qui', fp], ['p da autocorrelação (motor)', 'p_auto', fp],
        ['p do Ljung-Box', 'p_ljung_box', fp], ['p do Monte Carlo', 'p_mc', fp], ['Simulações', 'sims', mil], ['Estado da evidência', 'estado', nm], ['Concursos ausentes', 'ausentes', mil]];
      h += `<div class="ig-h">Comparação: modelo antigo × modelo corrigido</div><div class="ig-tbl"><table style="min-width:520px"><tr><th>Indicador</th><th class="r">Antes (${esc((A.feito_em || '').slice(0, 16))})</th><th class="r">Depois${B.feito_em ? ` (${esc(B.feito_em.slice(0, 16))})` : ''}</th></tr>
        ${lin.map(([t, k, fn]) => `<tr><td>${t}</td><td class="r">${fx(A[k], fn)}</td><td class="r">${fx(B[k], fn)}</td></tr>`).join('')}</table></div>
        <div class="ig-sub">Antes: concursos ${A.de || '—'}–${A.ate || '—'}${A.id ? ` · a análise antiga continua no histórico (id ${esc(A.id)})` : ''}. ${B.feito_em ? `Depois: concursos ${B.de}–${B.ate}.` : 'A análise com o modelo corrigido roda sozinha ao abrir o app (cerca de 1 minuto); se não aparecer, clique em Rodar análise.'}</div>`;
    }
    const c = a.cruzamento, [ccor, ctit] = CL[c.classe] || CL.sem_analise, eg = D.estado_geral;
    h += `<div class="ig-h">Estado da evidência</div><div class="ig-ladder">${EST.map(([k, t, d]) => `<div class="ig-step${eg === k ? ' on' : ''}" style="--sc:${CL[k][0]}"><b>${t}</b><small>${d}</small></div>`).join('')}</div>
      <div class="ig-sub" style="margin-top:6px">Estado geral desta modalidade: <b style="color:${(CL[eg] || CL.sem_analise)[0]}">${(CL[eg] || CL.sem_analise)[1]}</b>. Normal, Observação e Investigação vêm da análise atual; Confirmação e Normalização só saem de testes com concursos <b>posteriores</b> à descoberta.</div>`;
    h += `<div class="ig-h">Central de cruzamento · análise atual</div><div class="ig-cross" style="--cc:${ccor}"><div class="ig-verd"><b>${ctit}</b><p>${esc(c.texto)}</p>
      ${c.familias ? `<small>Decisão por família (limite p &lt; ${f(c.limite_familia, 3)}): frequência p = ${fp(c.familias.frequencia)} · dependência p = ${fp(c.familias.dependencia)}.<br>${esc(c.independencia)}</small><br>` : ''}<small>${esc(c.aviso)}</small></div>
      ${[['Motor 01 · Qui-quadrado', a.qui.p, `χ² = ${f(a.qui.estatistica, 1)} (gl ${a.qui.gl})`], ['Motor 02 · Autocorrelação', a.auto.p, `r₁ = ${f(a.auto.r1, 3)} · Q = ${f(a.auto.ljung_box, 1)}`], ['Motor 03 · Monte Carlo', a.mc.p, `${mil(a.mc.simulacoes_feitas)} séries`]]
        .map(([t, p, d]) => `<div class="ig-mt" style="--mc:${cp(p)}"><span>${t}</span><b>p ${p < 0.0001 ? '' : '= '}${fp(p)}</b><small>${tp(p)}</small><small>${d}</small></div>`).join('')}</div>`;

    const q = a.qui, au = a.auto, mc = a.mc;
    h += `<div class="ig-grid3">
    <div class="ig-pan"><div class="ig-h2">Motor 01 · Qui-quadrado</div><dl>
      <dt>Estatística χ² (ajustada)</dt><dd>${f(q.estatistica, 2)}</dd><dt>Graus de liberdade</dt><dd>${q.gl}</dd><dt>Valor-p</dt><dd>${fp(q.p)}</dd>
      <dt>Esperado por ${a.modo === 'digitos' ? 'dígito/posição' : 'número'}</dt><dd>${f(q.esperado_por_numero, 2)}</dd><dt>Maior desvio (z)</dt><dd>${f(q.maior_desvio_z, 2)}</dd>
      <dt>Fora após Bonferroni</dt><dd>${q.numeros_fora_bonferroni.length ? esc(q.numeros_fora_bonferroni.join(', ')) : 'nenhum'}</dd>
      <dt>Fora após FDR (B-H)</dt><dd>${q.numeros_fora_fdr.length ? esc(q.numeros_fora_fdr.join(', ')) : 'nenhum'}</dd></dl>
      <div class="ig-note">${q.condicoes.map(esc).join('<br>')}</div></div>
    <div class="ig-pan"><div class="ig-h2">Motor 02 · Autocorrelação</div><dl>
      <dt>r₁ (concurso seguinte)</dt><dd>${f(au.r1, 4)} <small>p ${fp(au.p_r1)}</small></dd><dt>Ljung-Box (lags 1–${au.lags})</dt><dd>${f(au.ljung_box, 2)} <small>p ${fp(au.p_ljung_box)}</small></dd>
      <dt>Lags significativos (Bonferroni)</dt><dd>${au.lags_significativos.length ? au.lags_significativos.join(', ') : 'nenhum'}</dd>
      <dt>Repetição média</dt><dd>${f(au.repeticao_media, 3)} <small>esperado ${f(au.repeticao_esperada, 3)} · p ${fp(au.p_repeticao)}</small></dd>
      ${au.comparacao_metades ? `<dt>1ª × 2ª metade (r₁)</dt><dd>${f(au.comparacao_metades.r1_primeira_metade, 3)} × ${f(au.comparacao_metades.r1_segunda_metade, 3)} <small>p ${fp(au.comparacao_metades.p)}</small></dd>` : ''}
      <dt>p do motor</dt><dd>${fp(au.p)}</dd></dl><div class="ig-note">${esc(au.nota_p)}</div></div>
    <div class="ig-pan"><div class="ig-h2">Motor 03 · Monte Carlo</div><dl>
      <dt>Simulações</dt><dd>${mil(mc.simulacoes_feitas)} de ${mil(mc.simulacoes_pedidas)}</dd><dt>Semente</dt><dd>${mc.semente}</dd><dt>Tempo</dt><dd>${f(mc.segundos, 1)} s (${mc.motor})</dd>
      ${mc.testes.map(t => `<dt>${esc(t.nome)}</dt><dd>p ${fp(t.p)} <small>IC ${f(t.ic95_p[0], 3)}–${f(t.ic95_p[1], 3)}</small></dd>`).join('')}
      <dt>p global</dt><dd>${fp(mc.p)}</dd></dl><div class="ig-note">${esc(mc.nota_p)} Reproduza com a mesma semente e o mesmo período.</div></div></div>`;

    h += `<div class="ig-h">Investigações e confirmação independente</div>`;
    if (!D.investigacoes.length) h += `<div class="ig-pan"><div class="ig-note" style="border:0;margin:0;padding:0">Nenhuma investigação aberta. Uma investigação abre quando a análise da janela padrão (até ${mil(D.janela_max)} concursos) mostra desvio significativo. A partir daí, a hipótese fica registrada e só é testada com concursos que saírem <b>depois</b> dela, em ${D.verificacoes.join(', ')} concursos novos (p &lt; ${f(D.alfa_verificacao, 4)} em cada verificação).</div></div>`;
    D.investigacoes.forEach(inv => {
      const [sc, stt] = ST[inv.status] || ['#7f9a8c', inv.status], hp = inv.hipotese || {}, rot = hp.rotulos || {};
      const prox = D.verificacoes.find(m => !inv.verificacoes.some(v => v.marco === m && v.fase === inv.fase && v.base_ate === inv.base_ate));
      const nums = [...(hp.acima || []).map(i => (rot[i] || i) + '↑'), ...(hp.abaixo || []).map(i => (rot[i] || i) + '↓')];
      h += `<div class="ig-pan ig-inv" style="--sc:${sc}"><div class="ig-row" style="margin:0 0 8px"><b style="color:${sc}">${stt}</b><span class="ig-sub">aberta em ${esc(inv.aberta_em.slice(0, 16))}</span></div><dl>
        ${inv.motivo ? `<dt>Motivo do encerramento</dt><dd>${esc(inv.motivo)}${inv.encerrada_em ? ` <small>(${esc(inv.encerrada_em.slice(0, 16))})</small>` : ''}</dd>` : ''}
        <dt>Origem (dados da descoberta)</dt><dd>concursos ${inv.origem_de}–${inv.origem_ate} · n ${mil(inv.n_origem)}</dd>
        <dt>Famílias com desvio</dt><dd>${esc(inv.familias.map(x => ({ frequencia: 'frequência', dependencia: 'dependência' })[x] || x).join(', ') || '—')}</dd>
        <dt>Hipótese registrada</dt><dd>${nums.length ? esc(nums.join(' ')) : hp.frequencia ? 'frequências (global)' : ''}${(hp.dependencia || []).length ? ' dependência: ' + esc(hp.dependencia.join(', ')) : ''}</dd>
        <dt>${inv.fase === 'monitoramento' ? 'Monitoramento após confirmação' : 'Dados independentes'}</dt><dd>${mil(inv.novos_disponiveis)} concursos após ${inv.base_ate}${prox && !['normalizada', 'erro_modelo'].includes(inv.status) ? ` · próxima verificação com ${prox}` : ''}</dd>
        ${inv.reconfirmacoes ? `<dt>Reconfirmações (blocos sem sobreposição)</dt><dd>${inv.reconfirmacoes}</dd>` : ''}</dl>
        ${inv.verificacoes.length ? `<div class="ig-tbl" style="margin-top:8px"><table style="min-width:520px"><tr><th>Fase</th><th class="r">Concursos novos</th><th>Período</th><th class="r">p</th><th>Resultado</th></tr>${inv.verificacoes.map(v => `<tr><td>${v.fase === 'monitoramento' ? 'monitoramento' : 'confirmação'}</td><td class="r">${v.marco}</td><td>${v.de}–${v.ate}</td><td class="r">${fp(v.p)}</td><td>${v.p < D.alfa_verificacao ? '<span style="color:#ff6b5b">confirmou</span>' : v.p >= 0.5 ? '<span style="color:#5aa9ff">não reproduzido</span>' : 'inconclusivo'}</td></tr>`).join('')}</table></div>` : ''}
        <div class="ig-note">Análises seguidas compartilham até ${mil(D.janela_max - 1)} concursos; repetir o mesmo alarme não conta como confirmação. Só contam as verificações acima, feitas com concursos que não participaram da descoberta.</div></div>`;
    });
    const cards = [['freq', 'Frequência observada × teórica', gFreq(a)], ['medias', 'Evolução das médias históricas', gMedias(a)], ['hist', 'Distribuição dos resultados simulados', gHist(a)],
      ['mapa', 'Mapa de calor das frequências', gMapa(a)], ['fac', 'Autocorrelação (FAC)', gFac(a)], ['pevol', 'Evolução dos valores-p', gPevol(a)],
      ['tam', 'Comparação entre tamanhos de amostra', gTam(a)], ['ic', 'Intervalos de confiança (Monte Carlo)', gIC(a)], ['conv', 'Convergência das médias observadas', gConv(a)]];
    h += `<div class="ig-h">Painel de gráficos</div><div class="ig-charts">${cards.map(([k, t, c]) => `<div class="ig-card"><div class="ig-row" style="margin:0 0 6px"><div class="ig-h2" style="margin:0">${t}</div>${c.includes('<svg') ? `<button type="button" class="ig-mini" data-ig-png="${k}">Baixar PNG</button>` : ''}</div>${c}</div>`).join('')}</div>`;

    h += `<div class="ig-h">Validação científica e limitações</div><div class="ig-pan"><ul>${a.limitacoes.map(x => `<li>${esc(x)}</li>`).join('')}
      <li>Significância: valor-p (probabilidade de um desvio igual ou maior se o sorteio for honesto). Magnitude: z (quantos desvios-padrão) e χ². São coisas diferentes: com muitos dados, desvios minúsculos podem ser significativos.</li>
      ${a.validacao.ausentes ? `<li>${mil(a.validacao.ausentes)} concursos ausentes no intervalo guardado (ex.: ${a.validacao.ausentes_exemplos.slice(0, 8).join(', ')}). Use “Baixar histórico” para completar.</li>` : ''}</ul></div>`;

    h += `<div class="ig-h">Histórico das análises <span class="ig-sub">(${D.historico.length})</span></div>
    <div class="ig-row"><button type="button" class="ig-go" data-ig-pacote>Pacote para IA (.zip): gráficos + relatório + dados</button><a class="ig-btn" href="/api/intel/csv?id=${encodeURIComponent(a.id)}&tipo=resumo">CSV · resumo desta análise</a><a class="ig-btn" href="/api/intel/csv?id=${encodeURIComponent(a.id)}&tipo=numeros">CSV · números</a><a class="ig-btn" href="/api/intel/csv?id=${encodeURIComponent(a.id)}&tipo=historico">CSV · histórico completo</a></div>
    <div class="ig-tbl"><table><tr><th>Quando</th><th>Origem</th><th class="r">Concursos</th><th>Até</th><th class="r">Simulações</th><th class="r">Semente</th><th class="r">p χ²</th><th class="r">p auto</th><th class="r">p MC</th><th>Classificação</th></tr>
    ${D.historico.slice(0, 40).map(r => `<tr data-ig-id="${esc(r.id)}" title="Clique para abrir esta análise" style="cursor:pointer"${r.id === a.id ? ' class="on"' : ''}><td>${esc(r.feito_em.slice(5, 16))}</td><td>${esc(r.origem)}${r.modelo === 'v1' ? ' <small style="color:#9aa7b0">(modelo antigo)</small>' : ''}</td><td class="r">${mil(r.n)}</td><td>${r.ate}</td><td class="r">${mil(r.sims)}</td><td class="r">${r.semente}</td><td class="r" style="color:${cp(r.p_qui)}">${fp(r.p_qui)}</td><td class="r" style="color:${cp(r.p_auto)}">${fp(r.p_auto)}</td><td class="r" style="color:${cp(r.p_mc)}">${fp(r.p_mc)}</td><td style="color:${(CL[r.classe] || CL.sem_analise)[0]}">${(CL[r.classe] || CL.sem_analise)[1]}</td></tr>`).join('')}</table></div>`;

    h += `<details class="ig-pan"><summary>Metodologia e fórmulas</summary><div class="ig-met2">
      <p><b>Janela de análise:</b> até ${mil(D.janela_max)} concursos mais recentes. Com menos guardados, usa todos (10, 11, 12…). Ao passar de 1.000, cada concurso novo entra e o mais antigo sai da análise; nada é apagado do histórico.</p>
      <p><b>Motor 01:</b> χ² = (U−1)/U · Σ (Oᵢ − E)² / (n·p·(1−p)), com E = n·p, p = K/U e gl = U−1. O fator (U−1)/U corrige o fato de as dezenas de um concurso serem sorteadas sem reposição. z por número = (Oᵢ − E)/√(n·p·(1−p)); correções de Bonferroni (p·U) e Benjamini-Hochberg (FDR). IC de Wilson a 95%. Federal (modelo v2-centena): χ² de Pearson dos dígitos 0–9 nas posições 3, 4 e 5 dos 5 prêmios (gl = 27); o 1º e o 2º algarismos ficam fora porque dependem da emissão de bilhetes.</p>
      <p><b>Motor 02:</b> FAC da soma das dezenas (Federal: centena do 1º prêmio, os 3 últimos algarismos), rₖ = Σ(xₜ−x̄)(xₜ₊ₖ−x̄)/Σ(xₜ−x̄)²; faixa ±1,96/√n; Ljung-Box Q = n(n+2)·Σ rₖ²/(n−k) ~ χ²(L). Repetição entre concursos seguidos comparada com a hipergeométrica (média K²/U; na Federal, posições 3 a 5 iguais às do 1º prêmio anterior, esperado 0,3). Metades comparadas pelo z de Fisher. p do motor = 3 × menor p.</p>
      <p><b>Motor 03:</b> gera séries do mesmo tamanho sob sorteio honesto com gerador pseudoaleatório de semente registrada (numpy PCG64 ou Mersenne Twister). p empírico = (k+1)/(N+1); IC do p por Wilson; p global = 5 × menor p (Bonferroni).</p>
      <p><b>Estados:</b> a decisão é por família de hipóteses, não por motor: Frequência (Motor 01 + testes de frequência do Monte Carlo) e Dependência (Motor 02 + testes de dependência do Monte Carlo), cada uma com limite 0,05/2. Normal: nenhum p &lt; 0,05. Observação: algum p &lt; 0,05 sem significância por família, ou n &lt; 30. Investigação: alguma família significativa. A investigação registra a hipótese (números e direção, ou subteste de dependência) e o último concurso usado. Confirmação independente: a hipótese é testada só com concursos posteriores, em 100, 250, 500 e 1.000 novos, com α = 0,05/4 por verificação; se confirmar, passa a ser monitorada em novos blocos sem sobreposição. Normalização: numa verificação o efeito não aparece (p ≥ 0,5) ou a última verificação não confirma. Isso quer dizer que o desvio <b>não foi reproduzido</b>, não que a ausência dele foi demonstrada: com amostras de 100 a 1.000 concursos, desvios pequenos podem passar sem ser detectados.</p>
      <p><b>Limitações:</b> testes detectam desvios, não os explicam; resultados históricos não preveem sorteios futuros; o p analítico do χ² é aproximado quando o esperado por número é menor que 5 (prefira o Monte Carlo).</p></div></details></div>`;
    return h;
  }

  function clique(e) {
    const tr = e.target.closest('tr[data-ig-id]');
    if (tr) { abrir(tr.dataset.igId); return true; }
    const b = e.target.closest('[data-ig-slug],[data-ig-run],[data-ig-stop],[data-ig-hist],[data-ig-hist-dl],[data-ig-lacunas],[data-ig-png],[data-ig-pacote]'); if (!b) return false;
    if (b.dataset.igPng) { baixarPng(b.dataset.igPng); return true; }
    if (b.hasAttribute('data-ig-pacote')) { pacote(b); return true; }
    if (b.dataset.igSlug) { sel.slug = b.dataset.igSlug; D = null; carregar(true); window.App.render(); }
    else if (b.hasAttribute('data-ig-run')) post('/api/intel/rodar', { slug: sel.slug, janela: sel.janela, sims: +sel.sims, semente: sel.semente, tempo_max: +sel.tempo });
    else if (b.hasAttribute('data-ig-stop')) post('/api/intel/parar', {});
    else if (b.dataset.igHist) { hist = b.dataset.igHist; window.App.render(); }
    else if (b.hasAttribute('data-ig-hist-dl')) post('/api/intel/historico', { slug: sel.slug, alvo: 1000 });
    else if (b.hasAttribute('data-ig-lacunas')) post('/api/intel/historico', { slug: sel.slug, alvo: 1000, lacunas: true });
    return true;
  }
  async function abrir(id) {
    try { const r = await fetch('/api/intel?id=' + encodeURIComponent(id)); const d = await r.json();
      if (d.erro) { window.App.toast('Detalhes completos guardados só para as 40 análises mais recentes'); return; }
      D.atual = d; fixo = id; window.App.render(); window.App.toast('Análise de ' + d.feito_em.slice(0, 16) + ' aberta'); } catch (e) { }
  }
  /* ---------------- exportação: PNG com legenda e metodologia escritas + pacote para IA ---------------- */
  function defsGraficos(a) {
    const comHist = k => { const v = hist; hist = k; const s = gHist(a); hist = v; return s; };
    return [['freq', '01_frequencia_observada_x_teorica', 'Frequência observada × teórica', () => gFreq(a)],
      ['medias', '02_evolucao_das_medias', 'Evolução das médias históricas', () => gMedias(a)],
      ['hist', '03a_distribuicao_simulada_qui_quadrado', 'Distribuição simulada · Qui-quadrado', () => comHist('chi')],
      ['hist_r1', '03b_distribuicao_simulada_autocorrelacao', 'Distribuição simulada · Autocorrelação lag 1', () => comHist('r1')],
      ['hist_rep', '03c_distribuicao_simulada_repeticao', 'Distribuição simulada · Repetição média', () => comHist('rep')],
      ['mapa', '04_mapa_de_calor', 'Mapa de calor das frequências', () => gMapa(a)],
      ['fac', '05_autocorrelacao_fac', 'Autocorrelação (FAC)', () => gFac(a)],
      ['pevol', '06_evolucao_dos_valores_p', 'Evolução dos valores-p', () => gPevol(a)],
      ['tam', '07_comparacao_tamanhos_de_amostra', 'Comparação entre tamanhos de amostra', () => gTam(a)],
      ['ic', '08_intervalos_de_confianca_mc', 'Intervalos de confiança (Monte Carlo)', () => gIC(a)],
      ['conv', '09_convergencia_das_medias', 'Convergência das médias observadas', () => gConv(a)]];
  }
  function linhasTexto(ctx, txt, larg) {
    const out = []; txt.split('\n').forEach(par => { let l = ''; par.split(' ').forEach(w => { const t = l ? l + ' ' + w : w; if (ctx.measureText(t).width > larg && l) { out.push(l); l = w; } else l = t; }); out.push(l); }); return out;
  }
  async function png(a, def) {
    const html = def[3](); if (!html.includes('<svg')) return null;
    const box = document.createElement('div'); box.innerHTML = html.replace(/<br\s*\/?>/g, '\n');
    const svgEl = box.querySelector('svg'); const vb = svgEl.getAttribute('viewBox').split(' ').map(Number);
    svgEl.setAttribute('xmlns', 'http://www.w3.org/2000/svg'); svgEl.setAttribute('width', vb[2]); svgEl.setAttribute('height', vb[3]);
    svgEl.insertAdjacentHTML('afterbegin', "<style>text{font:13px 'JetBrains Mono',Consolas,monospace}text:not([fill]){fill:#8fa89b}</style>");
    const img = new Image(); img.src = 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(new XMLSerializer().serializeToString(svgEl)); await img.decode();
    const legItens = [...box.querySelectorAll('.ig-leg span')].map(s => [(s.querySelector('i') || {}).style ? s.querySelector('i').style.background : '#ccc', s.textContent.trim()]);
    const met = (box.querySelector('.ig-met') || {}).textContent || '';
    const W = 1400, pad = 40, esc2 = (W - 2 * pad) / vb[2], ch = vb[3] * esc2;
    const cv = document.createElement('canvas'), ctx = cv.getContext('2d');
    ctx.font = '19px Arial'; const L1 = []; let lin = [], larg = 0;   // legenda com quadradinhos coloridos
    legItens.forEach(([c, t]) => { const w = 26 + ctx.measureText(t).width + 30; if (larg + w > W - 2 * pad && lin.length) { L1.push(lin); lin = []; larg = 0; } lin.push([c, t]); larg += w; });
    if (lin.length) L1.push(lin); ctx.font = '18px Arial';
    const cab = `${a.nome} · concursos ${a.de_concurso}–${a.ate_concurso} · n = ${a.concursos_usados} · ${a.mc.simulacoes_feitas} simulações (semente ${a.mc.semente}) · análise de ${a.feito_em}`;
    const L0 = linhasTexto(ctx, cab, W - 2 * pad), L2 = linhasTexto(ctx, met.trim(), W - 2 * pad);
    cv.width = W; cv.height = 70 + L0.length * 26 + 16 + ch + 20 + L1.length * 28 + 14 + L2.length * 26 + pad;
    ctx.fillStyle = '#0b1210'; ctx.fillRect(0, 0, W, cv.height);
    let y = 52; ctx.fillStyle = '#ffffff'; ctx.font = 'bold 30px Arial'; ctx.fillText(def[2], pad, y);
    ctx.font = '18px Arial'; ctx.fillStyle = '#9fb7aa'; L0.forEach(l => { y += 26; ctx.fillText(l, pad, y); });
    y += 16; ctx.drawImage(img, pad, y, W - 2 * pad, ch); y += ch + 20;
    ctx.font = '19px Arial'; L1.forEach(l => { y += 28; let x = pad; l.forEach(([c, t]) => { ctx.fillStyle = c; ctx.fillRect(x, y - 15, 18, 18); ctx.fillStyle = '#d7e6dd'; ctx.fillText(t, x + 26, y); x += 26 + ctx.measureText(t).width + 30; }); });
    y += 14; ctx.font = '18px Arial'; ctx.fillStyle = '#a9bdb2'; L2.forEach(l => { y += 26; ctx.fillText(l, pad, y); });
    return cv.toDataURL('image/png');
  }
  function baixarArquivo(url, nome) { const l = document.createElement('a'); l.href = url; l.download = nome; document.body.appendChild(l); l.click(); l.remove(); }
  async function baixarPng(k) {
    const a = D && D.atual; if (!a) return;
    const def = defsGraficos(a).find(d => d[0] === (k === 'hist' ? 'hist' + (hist === 'chi' ? '' : '_' + hist) : k)) || defsGraficos(a).find(d => d[0] === k);
    try { const u = await png(a, def); if (u) baixarArquivo(u, `${a.slug}_${a.ate_concurso}_${def[1]}.png`); } catch (e) { window.App.toast('Não foi possível gerar a imagem: ' + e.message); }
  }
  async function pacote(btn) {
    const a = D && D.atual; if (!a) return; btn.disabled = true; const txt = btn.textContent; btn.textContent = 'Gerando gráficos…';
    try {
      const imagens = [];
      for (const def of defsGraficos(a)) { const u = await png(a, def); if (u) imagens.push({ nome: def[1] + '.png', titulo: def[2], png: u.split(',')[1] }); }
      btn.textContent = 'Montando o pacote…';
      const r = await fetch('/api/intel/pacote', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ id: a.id, imagens }) });
      if (!r.ok) { const er = (await r.json()).erro || 'erro'; throw new Error(er === 'loteria inválida' ? 'o motor antigo do app ainda está rodando. Dê dois cliques no iniciar.bat e aperte F5' : er); }
      const blob = await r.blob(); const u = URL.createObjectURL(blob);
      baixarArquivo(u, `pacote_IA_${a.slug}_${a.ate_concurso}.zip`); setTimeout(() => URL.revokeObjectURL(u), 5000);
      window.App.toast(`Pacote gerado com ${imagens.length} gráficos`);
    } catch (e) { window.App.toast('Erro ao gerar o pacote: ' + e.message); }
    btn.disabled = false; btn.textContent = txt;
  }
  function mudanca(e) { const k = e.target.dataset && e.target.dataset.igK; if (k) sel[k] = e.target.value; }
  function slug(s) { if (s && sel.slug !== s) { sel.slug = s; D = null; } }
  return { html, clique, mudanca, carregar, slug };
})();
