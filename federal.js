/* Aba "Federal": sugestão de bilhetes, cadastro e conferência automática. */
(function () {
  const F = { form: { numero: '', fracoes: '1', concurso: '', qtd: '1', nome: '' }, confirma: null };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const brl = v => typeof v === 'number' ? v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: 2 }) : '';
  const COR = '#2563eb';

  document.head.insertAdjacentHTML('beforeend', `<style>
  .fd-sec{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:14px;border-top:5px solid ${COR}}
  .fd-sec h3{margin:0 0 8px;font-size:18px}
  .fd-num{display:inline-block;font:700 24px 'JetBrains Mono',monospace;letter-spacing:2px;padding:6px 14px;border:2px solid ${COR};border-radius:10px;margin:4px 8px 4px 0}
  .fd-sug{display:flex;flex-wrap:wrap;gap:10px;margin:10px 0}
  .fd-sug div{display:grid;gap:6px;justify-items:center}
  .fd-sug button{min-height:36px;padding:4px 12px;font-size:14px}
  .fd-form{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px;align-items:end}
  .fd-form label{font-size:14px;color:var(--mut);display:block;margin-bottom:4px}
  .fd-bil{border-top:1px solid var(--line);padding:10px 0;display:flex;flex-wrap:wrap;gap:6px 14px;align-items:center;justify-content:space-between}
  .fd-bil .fd-num{font-size:20px;margin:0}
  .fd-r{font-size:15px}.fd-r.win{color:var(--ok);font-weight:800}.fd-r.quase{color:var(--warn);font-weight:700}
  .fd-res td{font:600 16px 'JetBrains Mono',monospace}
  .fd-mut{font-size:13px;color:var(--mut)}
  </style>`);

  const est = () => window.App && App.estado && App.estado();
  function horaSorteio(data) {
    const [dd, mm, yy] = data.split('/').map(Number), d = new Date(yy, mm - 1, dd);
    d.setHours(d.getDay() === 0 ? 11 : 20, 0, 0, 0); return d;
  }

  function resultadoTxt(v) {
    if (!v) return '<span class="fd-r fd-mut">aguardando o sorteio</span>';
    if (v.premiado) {
      const val = v.premio_suas_fracoes ? ` · ${brl(v.premio_suas_fracoes)} pelas suas ${v.fracoes} fração(ões)` : ' · valor no rateio da Caixa';
      const tb = v.todos.length > 1 ? `<div class="fd-mut">Também coincide: ${esc(v.todos.slice(1).join(', '))} (a Caixa paga conforme o plano de premiação)</div>` : '';
      return `<div><div class="fd-r win">PREMIADO! ${esc(v.melhor)}${val}</div>${tb}</div>`;
    }
    if (v.quase) return `<div class="fd-r quase">QUASE! ${esc(v.quase)}</div>`;
    return '<span class="fd-r">não premiado</span>';
  }

  function html() {
    const S = est(); if (!S || !S.federal) return '<div class="empty">Carregando…</div>';
    const fd = S.federal, prox = fd.proximo || {}, pc = fd.proximo_concurso;
    if (!F.form.concurso && pc) F.form.concurso = String(pc);
    let h = '';

    // próximo sorteio
    h += `<div class="fd-sec"><h3>Loteria Federal${pc ? ` · próximo concurso ${pc}` : ''}</h3>`;
    if (prox.data) {
      const t = horaSorteio(prox.data);
      h += `<div class="cd" style="--c:${COR}" data-alvo="${t.getTime()}"><small>${t.toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: '2-digit' })} às ${t.getHours()}h${prox.estimativa ? ' · 1º prêmio ' + brl(prox.estimativa) : ''}</small><b></b></div>`;
    }
    h += `<div class="fd-mut">Cada bilhete concorre aos 5 prêmios e às faixas menores: milhar, centena e dezena de qualquer prêmio; aproximação anterior e posterior ao 1º; dezenas finais próximas à do 1º; e unidade do 1º.</div></div>`;

    // sugestão
    const sg = fd.sugestao;
    h += `<div class="fd-sec"><h3>Sugestão de bilhetes</h3>
      <button type="button" class="pri" id="fdSug">${sg ? 'Sortear outros 5 números' : 'Sugerir 5 bilhetes'}</button>`;
    if (sg) {
      h += `<div class="fd-sug">${sg.numeros.map(n => `<div><span class="fd-num">${n}</span><button type="button" data-fd-usa="${n}">Usar este</button></div>`).join('')}</div>
        <div class="fd-mut">Sorteados ao acaso em ${esc(sg.em.slice(8, 10) + '/' + sg.em.slice(5, 7) + ' ' + sg.em.slice(11))}, entre 00001 e 83999, faixa que existe em qualquer extração atual. Procure um deles na lotérica ou no site da Caixa; se não houver, qualquer outro vale o mesmo. Na Federal todos os bilhetes têm a mesma chance e o prêmio não é dividido, então nenhuma escolha dá vantagem.</div>`;
    } else {
      h += `<div class="fd-mut" style="margin-top:8px">Gera 5 números de bilhete ao acaso para você procurar na lotérica.</div>`;
    }
    h += '</div>';

    // cadastro
    const f = F.form;
    h += `<div class="fd-sec"><h3>Cadastrar bilhete</h3><div class="fd-form">
      <div><label for="fdNum">Número do bilhete</label><input id="fdNum" inputmode="numeric" maxlength="5" placeholder="00000" value="${esc(f.numero)}" style="font:700 20px 'JetBrains Mono',monospace;letter-spacing:2px"></div>
      <div><label for="fdFr">Frações (1 a 10)</label><input id="fdFr" type="number" min="1" max="10" value="${esc(f.fracoes)}"></div>
      <div><label for="fdConc">Concurso</label><input id="fdConc" type="number" value="${esc(f.concurso)}"></div>
      <div><label for="fdQtd">Repetir por quantas extrações</label><input id="fdQtd" type="number" min="1" max="12" value="${esc(f.qtd)}"></div>
      <div><label for="fdNome">Nome (opcional)</label><input id="fdNome" maxlength="60" value="${esc(f.nome)}"></div>
      <div><button type="button" class="pri" id="fdSalva" style="width:100%">Salvar bilhete</button></div></div>
      <div class="fd-mut" style="margin-top:8px">O bilhete inteiro tem 10 frações; o prêmio é proporcional às frações que você comprou.</div></div>`;

    // meus bilhetes
    const jogos = [...(fd.jogos || [])].sort((a, b) => Math.max(...b.concursos) - Math.max(...a.concursos));
    h += `<div class="fd-sec"><h3>Meus bilhetes (${jogos.length})</h3>`;
    if (!jogos.length) h += '<div class="fd-mut">Nenhum bilhete cadastrado.</div>';
    for (const j of jogos) {
      const linhas = j.concursos.map(c => `<div style="margin:2px 0"><span class="fd-mut">concurso ${c}:</span> ${resultadoTxt((j.conferencias || {})[String(c)])}</div>`).join('');
      const conf = F.confirma === j.id;
      h += `<div class="fd-bil"><div><span class="fd-num">${esc(j.bilhete)}</span> <span class="tag">${j.fracoes} fração(ões)</span> ${j.nome ? `<b>${esc(j.nome)}</b>` : ''}${linhas}</div>
        <button type="button" data-fd-del="${j.id}">${conf ? 'Confirmar exclusão' : 'Excluir'}</button></div>`;
    }
    h += '</div>';

    // últimos resultados
    if (fd.resultados.length) {
      h += `<div class="fd-sec"><h3>Últimos resultados</h3><div style="overflow-x:auto"><table class="fd-res"><tr><th>Concurso</th><th>Data</th><th>1º</th><th>2º</th><th>3º</th><th>4º</th><th>5º</th></tr>
        ${fd.resultados.slice(0, 8).map(r => `<tr><td>${r.concurso}</td><td style="font-family:inherit;font-weight:400">${esc(r.data || '')}</td>${r.dezenas.slice(0, 5).map(x => `<td>${esc(x)}</td>`).join('')}</tr>`).join('')}</table></div></div>`;
    }
    return h;
  }

  function lerForm() {
    const g = id => document.getElementById(id);
    if (!g('fdNum')) return;
    F.form = { numero: g('fdNum').value, fracoes: g('fdFr').value, concurso: g('fdConc').value, qtd: g('fdQtd').value, nome: g('fdNome').value };
  }
  document.addEventListener('input', e => { if (e.target.id && e.target.id.startsWith('fd')) lerForm(); });

  function clique(e) {
    const b = e.target.closest('button'); if (!b) return false;
    if (b.id === 'fdSug') { lerForm(); App.acao('/api/federal/sugestao', {}); return true; }
    if (b.dataset.fdUsa) { lerForm(); F.form.numero = b.dataset.fdUsa; App.render(); const n = document.getElementById('fdNum'); if (n) n.scrollIntoView({ block: 'center' }); return true; }
    if (b.id === 'fdSalva') {
      lerForm();
      App.acao('/api/federal/bilhete', { numero: F.form.numero, fracoes: F.form.fracoes, concurso: F.form.concurso, qtd: F.form.qtd, nome: F.form.nome })
        .then(ok => { if (ok) { F.form.numero = ''; F.form.nome = ''; App.render(); } });
      return true;
    }
    if (b.dataset.fdDel) {
      lerForm();
      if (F.confirma !== b.dataset.fdDel) { F.confirma = b.dataset.fdDel; App.render(); setTimeout(() => { F.confirma = null; App.render(); }, 4000); return true; }
      F.confirma = null; App.acao('/api/federal/excluir', { id: b.dataset.fdDel }); return true;
    }
    return false;
  }

  window.Federal = { html, clique };
})();
