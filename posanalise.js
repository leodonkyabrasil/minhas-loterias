/* Aba "Pós-sorteio": auditoria dos resultados e desempenho comparado ao acaso. Não gera nem altera jogos. */
(function () {
  const P = { d: null, erro: null, aberto: null, rel: {}, carregando: false };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const p2 = n => String(n).padStart(2, '0');
  const f = (x, d = 2) => typeof x === 'number' ? x.toLocaleString('pt-BR', { minimumFractionDigits: d, maximumFractionDigits: d }) : '—';
  const fp = p => p < 0.0001 ? '< 0,0001' : f(p, 4);
  const NOME_ORIGEM = { meus: 'Meus jogos', app: 'Sugestões do app', revisa30: 'Revisa 30 (jogo inteiro)', fixas: 'Revisa 30 (só as fixadas)' };

  document.head.insertAdjacentHTML('beforeend', `<style>
  .pa-sec{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:14px}
  .pa-sec h3{margin:0 0 6px;font-size:18px}
  .pa-grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(300px,1fr));gap:12px}
  .pa-card{border:1px solid var(--line);border-top:5px solid var(--c);border-radius:12px;padding:10px 12px}
  .pa-st{display:inline-block;padding:2px 9px;border-radius:999px;font-size:12.5px;font-weight:700;color:#fff;background:#6b7280}
  .pa-st.of{background:var(--ok)}.pa-st.pv{background:#c4170c}
  .pa-reg{display:flex;justify-content:space-between;gap:8px;border-top:1px dashed var(--line);padding:6px 0;font-size:14px}
  .pa-reg b.k{font:800 16px 'JetBrains Mono',monospace}
  .pa-tbl{width:100%;border-collapse:collapse;font-size:14px}.pa-tbl th,.pa-tbl td{padding:6px 8px;border-bottom:1px solid var(--line);text-align:left}
  .pa-tbl td.r,.pa-tbl th.r{text-align:right}
  .pa-v{font-weight:700}.pa-v.ok{color:var(--ok)}.pa-v.al{color:#c4170c}.pa-v.pq{color:var(--mut)}
  .pa-mut{font-size:13px;color:var(--mut)}
  .pa-ch{width:100%;height:170px}
  .pa-rel{border-top:1px solid var(--line);padding:8px 0}
  .pa-rel pre{white-space:pre-wrap;font-size:12px;max-height:340px;overflow:auto;background:color-mix(in srgb,var(--line) 30%,transparent);padding:8px;border-radius:8px}
  </style>`);

  async function carregar() {
    if (P.carregando) return; P.carregando = true;
    try { const r = await fetch('/api/posanalise'); P.d = await r.json(); P.erro = r.ok ? null : (P.d.erro || 'Erro'); }
    catch (e) { P.erro = e.message; }
    P.carregando = false;
    if (window.App && App.tab() === 'pos') App.render();
  }

  function grafico(serie, nome) {
    if (!serie || serie.length < 2) return '<div class="pa-mut">O gráfico aparece a partir de 2 concursos conferidos.</div>';
    const W = 600, H = 170, pad = 30, n = serie.length;
    const m = Math.max(...serie.map(s => Math.max(Math.abs(s.dif), s.banda))) || 1;
    const x = i => pad + (W - pad - 8) * (n === 1 ? 0 : i / (n - 1)), y = v => H / 2 - (H / 2 - 12) * v / m;
    const sup = serie.map((s, i) => `${x(i)},${y(s.banda)}`).join(' '), inf = serie.map((s, i) => `${x(i)},${y(-s.banda)}`).reverse().join(' ');
    const lin = serie.map((s, i) => `${x(i)},${y(s.dif)}`).join(' ');
    return `<svg class="pa-ch" viewBox="0 0 ${W} ${H}" role="img" aria-label="Acertos acumulados acima ou abaixo do esperado: ${esc(nome)}">
      <polygon points="${sup} ${inf}" fill="var(--c)" opacity=".12"/>
      <line x1="${pad}" x2="${W - 8}" y1="${H / 2}" y2="${H / 2}" stroke="var(--mut)" stroke-dasharray="4 4" stroke-width="1"/>
      <polyline points="${lin}" fill="none" stroke="var(--c)" stroke-width="2.5"/>
      <text x="${pad}" y="12" font-size="11" fill="var(--mut)">+${f(m, 1)}</text><text x="${pad}" y="${H - 3}" font-size="11" fill="var(--mut)">−${f(m, 1)}</text>
      <text x="${W - 8}" y="${H - 3}" font-size="11" fill="var(--mut)" text-anchor="end">${serie[n - 1].n} bilhetes · ${n} concursos</text></svg>`;
  }

  function html() {
    let h = `<div class="pa-sec"><h3>Análise pós-sorteio</h3><div class="pa-mut">Audita cada resultado e compara seus acertos com o que o puro acaso daria. Só conta o que foi registrado <b>antes</b> do horário do sorteio. Nada aqui altera modelos ou sugestões: resultado de um concurso, frequência ou atraso não aumentam a chance de nenhuma dezena no próximo.</div>
      <div style="margin-top:8px"><button type="button" id="paAtu">Atualizar análise</button></div></div>`;
    if (P.erro) h += `<div class="alert err">${esc(P.erro)}</div>`;
    if (!P.d) return h + '<div class="empty">Carregando…</div>';
    const S = window.App && App.estado ? App.estado() : null, cor = s => (S && S.config && S.config[s] && S.config[s].cor) || '#555';

    // último concurso por modalidade
    h += `<div class="pa-sec"><h3>Último concurso de cada loteria</h3><div class="pa-grid">` + P.d.ultimos.map(u => {
      const st = u.status === 'oficial' ? '<span class="pa-st of">Oficial</span>' : u.status === 'provisório' ? '<span class="pa-st pv">Não oficial</span>' : '<span class="pa-st">Aguardando resultado</span>';
      let c = `<div class="pa-card" style="--c:${cor(u.slug)}"><div style="display:flex;justify-content:space-between;gap:6px"><b>${esc(u.nome)} · ${u.concurso}</b>${st}</div>`;
      if (u.dezenas) {
        c += `<div class="balls" style="--c:${cor(u.slug)};margin:6px 0">${u.dezenas.map(x => `<span class="ball sm hit">${p2(x)}</span>`).join('')}</div>`;
        c += `<div class="pa-mut">${u.ordem ? 'Ordem da extração: ' + u.ordem.map(p2).join(' · ') : 'Em ordem crescente (a fonte não informou a ordem da extração).'}${u.fontes ? ' · confirmado por ' + esc(u.fontes.join(' e ')) : ''}</div>`;
        if (u.validacao) { const bad = u.validacao.filter(v => !v.ok); c += `<div class="pa-mut">${bad.length ? '<b style="color:#c4170c">Validação falhou:</b> ' + bad.map(v => esc(v.teste) + (v.detalhe ? ' (' + esc(v.detalhe) + ')' : '')).join(', ') : 'Validação: concurso, data, quantidade, repetições e faixa OK'}</div>`; }
      }
      c += u.registros.length ? u.registros.map(r => `<div class="pa-reg"><span>${esc(NOME_ORIGEM[r.origem])} · ${esc(r.nome || 'bilhete')}${r.antes_do_sorteio ? '' : ' <small class="pa-mut">(feito depois do sorteio: não conta)</small>'}</span><span>${r.fixas ? `<small class="pa-mut">fixas: ${r.acertos_fixas} de ${r.fixas.length} (esperado ${f(r.esperado_fixas)}) · </small>` : ''}<b class="k">${r.acertos}</b> de ${r.K}${r.n !== r.K ? ` <small class="pa-mut">(${r.n} dezenas)</small>` : ''} · esperado ${f(r.esperado)}</span></div>`).join('')
        : (u.status === 'aguardando resultado' ? '' : '<div class="pa-mut" style="margin-top:6px">Nenhum bilhete nem sugestão neste concurso.</div>');
      return c + '</div>';
    }).join('') + '</div></div>';

    // desempenho acumulado
    h += `<div class="pa-sec"><h3>Desempenho acumulado comparado ao acaso</h3>`;
    if (!P.d.linhas.length) h += '<div class="pa-mut">Ainda não há concursos oficiais conferidos com bilhetes registrados antes do sorteio.</div>';
    else {
      h += `<div style="overflow-x:auto"><table class="pa-tbl"><tr><th>Loteria</th><th>Origem</th><th class="r">Concursos</th><th class="r">Bilhetes</th><th class="r">Média observada</th><th class="r">Média esperada</th><th class="r">Faixa do acaso (95%)</th><th class="r">p</th><th>Veredito</th></tr>` +
        P.d.linhas.map(l => `<tr><td>${esc(l.nome)}</td><td>${NOME_ORIGEM[l.origem]}</td><td class="r">${l.concursos}</td><td class="r">${l.bilhetes}</td><td class="r"><b>${f(l.media_obs)}</b></td><td class="r">${f(l.media_esp)}</td><td class="r">${f(l.faixa_acaso[0])} a ${f(l.faixa_acaso[1])}</td><td class="r">${fp(l.p)}</td>
          <td><span class="pa-v ${l.veredito === 'compatível com o acaso' ? 'ok' : l.veredito === 'amostra pequena' ? 'pq' : 'al'}">${esc(l.veredito)}</span></td></tr>`).join('') + '</table></div>';
      h += `<div class="pa-mut" style="margin-top:6px">Média esperada: n × K ÷ U (hipergeométrica). A faixa e o p consideram que bilhetes do mesmo concurso dividem o mesmo sorteio. Limite para "acima/abaixo do acaso": p < ${f(P.d.alfa, 4)} (0,05 ÷ ${P.d.testes} testes, Bonferroni). O veredito só aparece com ${P.d.min_concursos} concursos ou mais: bilhetes do mesmo concurso dividem o mesmo sorteio, então o que conta como observação independente é o concurso, não o bilhete. Mesmo 30 concursos detectam só desvios grandes. Mesmo um resultado acima do acaso precisaria se repetir em concursos novos antes de significar algo. ${esc(P.d.excluida)}</div>`;
      h += `<div class="pa-grid" style="margin-top:10px">` + P.d.linhas.map(l => `<div class="pa-card" style="--c:${cor(l.slug)}"><b>${esc(l.nome)} · ${NOME_ORIGEM[l.origem]}</b><div class="pa-mut">Acertos acumulados acima (+) ou abaixo (−) do esperado; faixa sombreada = 95% do acaso</div>${grafico(P.d.series[l.slug + ':' + l.origem], l.nome)}</div>`).join('') + '</div>';
    }
    h += '</div>';

    // relatórios
    h += `<div class="pa-sec"><h3>Relatórios pós-sorteio (${P.d.relatorios.length})</h3><div class="pa-mut">Gerados automaticamente quando a Caixa confirma o resultado. Cada relatório é gravado uma vez e não é reescrito; se a Caixa corrigir um resultado, a correção entra no histórico abaixo. "Retroativo" = resultado que já estava no app antes deste módulo existir.</div>
      <div style="margin:8px 0;font-weight:700;color:${P.d.integridade.ok ? 'var(--ok)' : '#c4170c'}">${P.d.integridade.ok ? `Integridade: ${P.d.integridade.registros_na_cadeia} registro(s) na cadeia conferidos, nenhum alterado ou excluído (selo SHA-256 encadeado).` : 'Integridade: problema encontrado: ' + P.d.integridade.problemas.map(esc).join('; ')}${P.d.integridade.somente_leitura ? ' <br>Modo somente leitura: nenhum relatório novo será gravado enquanto isso não for resolvido. Para recuperar, feche o app e copie a última cópia íntegra da pasta <code>' + esc(P.d.integridade.backups) + '</code> por cima de <code>dados/posanalise.json</code>.' : ''}</div>
      ${P.d.integridade.backup && P.d.integridade.backup.ok === false ? `<div style="color:#c4170c;font-weight:700">A última cópia de segurança falhou (${esc(P.d.integridade.backup.erro)}). Os relatórios foram gravados, mas sem cópia nova.</div>` : ''}
      ${P.d.integridade.ultimo_hash ? `<div class="pa-mut">Último selo: <code>${esc(P.d.integridade.ultimo_hash.slice(0, 16))}…</code>. Anote ou fotografe de vez em quando: se o arquivo inteiro for trocado, esse código não vai bater.</div>` : ''}
      ${Object.keys(P.d.pendentes || {}).length ? `<div style="margin:6px 0;color:var(--warn)"><b>Resultados não aceitos (não selados, fora das estatísticas):</b> ${Object.entries(P.d.pendentes).map(([k, v]) => esc(k) + ' — ' + v.falhas.map(f => esc(f.teste) + (f.detalhe ? ' (' + esc(f.detalhe) + ')' : '')).join(', ')).join('; ')}</div>` : ''}`;
    h += P.d.relatorios.map(r => {
      const ab = P.aberto === r.id;
      return `<div class="pa-rel"><b>${esc(r.nome)} ${r.concurso}</b> · ${esc(r.data || '')} · gerado ${esc(r.gerado_em)}${r.retroativo ? ' · <small>retroativo</small>' : ''} · ${r.contados} registro(s) contados · ${r.valido ? 'validação OK' : '<b style="color:#c4170c">validação falhou</b>'}${r.divergencias ? ` · <b style="color:var(--warn)">${r.divergencias} divergência(s) de conteúdo</b>` : ''}${r.resumo_fontes ? ` · fontes: ${r.resumo_fontes.igual} iguais${r.resumo_fontes.ordem_diferente ? `, ${r.resumo_fontes.ordem_diferente} em outra ordem (não é erro)` : ''}${r.resumo_fontes.sem_publicacao ? `, ${r.resumo_fontes.sem_publicacao} ainda sem publicar` : ''}` : ''}${r.selado_depois ? ' · <small>selado depois</small>' : ''}
        <div class="vv-acoes" style="margin-top:4px"><button type="button" data-pa-rel="${esc(r.id)}">${ab ? 'Fechar' : 'Ver relatório'}</button><a href="/api/posanalise/relatorio?id=${encodeURIComponent(r.id)}" download style="align-self:center">Baixar JSON</a></div>
        ${ab ? `<pre>${P.rel[r.id] ? esc(JSON.stringify(P.rel[r.id], null, 1)) : 'Carregando…'}</pre>` : ''}</div>`;
    }).join('') || '<div class="pa-mut" style="margin-top:6px">Nenhum ainda.</div>';
    h += '</div>';

    if (P.d.correcoes.length) h += `<div class="pa-sec"><h3>Correções registradas</h3>${P.d.correcoes.map(c => `<div class="pa-mut">${esc(c.em)} · ${esc(c.relatorio)}: ${esc(c.motivo)} (antes ${c.antes.map(p2).join(' ')} → depois ${c.depois.map(p2).join(' ')})</div>`).join('')}</div>`;
    h += `<div class="pa-sec"><h3>Versões do app e do modelo de sugestão</h3>${P.d.versoes.map(v => `<div class="pa-mut">${esc(v.em)} · app ${esc(v.versao_app)} · sugestões: ${esc(v.modelo_sugestao)}</div>`).join('')}</div>`;
    return h;
  }

  async function abrirRel(id) {
    try { P.rel[id] = await (await fetch('/api/posanalise/relatorio?id=' + encodeURIComponent(id))).json(); } catch (x) { P.rel[id] = { erro: x.message }; }
    App.render();
  }
  function clique(e) {
    const b = e.target.closest('button'); if (!b) return false;
    if (b.id === 'paAtu') { carregar(); return true; }
    if (b.dataset.paRel) {
      const id = b.dataset.paRel; P.aberto = P.aberto === id ? null : id; App.render();
      if (P.aberto && !P.rel[id]) abrirRel(id);
      return true;
    }
    return false;
  }

  window.PosAnalise = { html, carregar, clique };
})();
