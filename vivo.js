/* Aba "Ao vivo": acompanha os sorteios do dia.
   - Antes do horário: contagem regressiva.
   - Durante: você marca as bolas que vê na transmissão; os bilhetes são conferidos na hora (não oficial).
     Em paralelo o app consulta a Caixa a cada 30 s.
   - Quando a Caixa publica: as dezenas aparecem uma a uma, na ordem real do sorteio, e a conferência oficial substitui a sua. */
(function () {
  const V = { d: null, rev: {}, anim: null, poll: null, aberto: {}, erro: null };
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const p2 = n => String(n).padStart(2, '0');
  const brl = v => typeof v === 'number' ? v.toLocaleString('pt-BR', { style: 'currency', currency: 'BRL', maximumFractionDigits: v >= 1e5 ? 0 : 2 }) : '';
  const hm = iso => iso ? iso.slice(11, 19) : '';
  const PASSO_MS = 1600;           // intervalo entre uma bola e a próxima na revelação
  const RECENTE_MIN = 30;          // resultado visto há menos disso = revela bola por bola sozinho

  document.head.insertAdjacentHTML('beforeend', `<style>
  .vv-top{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:14px 16px;margin-bottom:14px}
  .vv-top p{margin:4px 0 10px;color:var(--mut);font-size:14px}
  .vv-top .lk{display:flex;flex-wrap:wrap;gap:8px}
  .vv-top a{display:inline-flex;align-items:center;min-height:44px;padding:8px 16px;border-radius:10px;border:1.5px solid var(--line);background:var(--card);color:var(--ink);font-weight:600;text-decoration:none}
  .vv-top a.pri{background:#c4170c;color:#fff;border-color:#c4170c}
  .vv-grid{display:grid;gap:14px}
  .vv .bd{padding:12px 14px}
  .vv-st{display:flex;flex-wrap:wrap;gap:6px 10px;align-items:center;font-size:14px;color:var(--mut)}
  .vv-pill{display:inline-flex;align-items:center;gap:6px;padding:3px 10px;border-radius:999px;font-weight:700;font-size:13px;color:#fff;background:#6b7280}
  .vv-pill.on{background:#c4170c}.vv-pill.on::before{content:'';width:8px;height:8px;border-radius:50%;background:#fff;animation:vvpis 1s infinite}
  .vv-pill.ok{background:var(--ok)}
  @keyframes vvpis{50%{opacity:.2}}
  .vv-bolas{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0}
  .vv-bolas .ball{width:50px;height:50px;font-size:19px}
  .vv-bolas .ball.vazia{border-style:dashed;opacity:.45;color:transparent}
  .vv-bolas .ball.nova{animation:vvpop .6s ease-out}
  .vv-bolas .ball.man{background:color-mix(in srgb,var(--c) 18%,var(--card))}
  @keyframes vvpop{0%{transform:scale(.2) rotate(-90deg);opacity:0}70%{transform:scale(1.15)}100%{transform:scale(1)}}
  .vv-fed{display:grid;gap:6px;margin:12px 0}
  .vv-fed div{display:flex;gap:12px;align-items:center;font:700 22px 'JetBrains Mono',monospace}
  .vv-fed small{font:600 13px Archivo,system-ui;color:var(--mut);width:70px}
  .vv-fed .vazia{opacity:.35}.vv-fed .nova{display:inline-block;animation:vvpop .6s ease-out}
  .vv-vol{display:grid;grid-template-columns:repeat(auto-fill,minmax(42px,1fr));gap:5px;margin:8px 0 4px}
  .vv-vol button{min-height:40px;padding:0;font:600 14px 'JetBrains Mono',monospace;border-radius:8px;border:1.5px solid color-mix(in srgb,var(--c) 45%,transparent)}
  .vv-vol button[aria-pressed=true]{background:var(--c);color:#fff;border-color:var(--c)}
  .vv-acoes{display:flex;flex-wrap:wrap;gap:8px;margin:6px 0}
  .vv-bil{border-top:1px solid var(--line);padding:10px 0 4px}
  .vv-bil .balls{margin:6px 0}
  .vv-bil .ac{font-weight:800}
  .vv-res{font-size:15px;margin-top:2px}
  .vv-res.win{color:var(--ok);font-weight:800}.vv-res.quase{color:var(--warn);font-weight:700}
  .vv-aviso{font-size:13px;color:var(--mut);margin:6px 0 0}
  .vv-cmp{margin-top:10px;padding:10px 12px;border-radius:10px;font-size:14px;background:color-mix(in srgb,var(--c) 8%,var(--card));border:1px solid var(--line)}
  </style>`);

  async function api(path, body) {
    const r = await fetch(path, body === undefined ? {} : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) });
    const j = await r.json(); if (!r.ok) throw new Error(j.erro || 'Erro'); return j;
  }
  const ativa = () => window.App && App.tab() === 'vivo';
  const chave = c => c.slug + ':' + c.concurso;
  function sequencia(c) {   // ordem real quando a fonte informa; senão, crescente
    const r = c.resultado; if (!r) return [];
    return c.slug === 'federal' ? r.dezenas : (r.ordem && r.ordem.length === r.dezenas.length ? r.ordem : r.dezenas);
  }

  function preparar() {
    for (const c of V.d.cards) {
      if (!c.resultado) continue;
      const k = chave(c), seq = sequencia(c);
      if (V.rev[k] === undefined) {
        const visto = c.resultado.detectado_em ? new Date(c.resultado.detectado_em).getTime() : 0;
        V.rev[k] = Date.now() - visto < RECENTE_MIN * 60000 ? 0 : seq.length;   // recente: revela bola por bola
      }
    }
    animar();
  }
  function animar() {
    if (V.anim) return;
    V.anim = setInterval(() => {
      let falta = false;
      for (const c of (V.d ? V.d.cards : [])) {
        if (!c.resultado) continue;
        const k = chave(c), n = sequencia(c).length;
        if (V.rev[k] < n) { V.rev[k]++; falta = falta || V.rev[k] < n; }
      }
      if (ativa()) App.render();
      if (!falta) { clearInterval(V.anim); V.anim = null; }
    }, PASSO_MS);
  }

  async function carregar() {
    clearTimeout(V.poll);
    try { V.d = await api('/api/aovivo'); V.erro = null; preparar(); }
    catch (e) { V.erro = e.message; }
    if (ativa()) {
      App.render();
      const vivo = V.d && V.d.cards.some(c => c.status === 'sorteando' || (c.status === 'aguardando' && c.hora_ms - Date.now() < 15 * 60000));
      V.poll = setTimeout(carregar, vivo ? 10000 : 30000);
    }
  }

  function conferir(c, j, mostradas) {
    const set = new Set(mostradas), hits = j.dezenas.filter(n => set.has(n));
    return { hits, n: hits.length };
  }

  function bilhetes(c, mostradas, oficialCompleto, manual, prov) {
    if (!c.jogos.length) return `<div class="vv-aviso">Nenhum bilhete cadastrado para o concurso ${c.concurso}. Cadastre na aba "Cadastrar jogo".</div>`;
    return `<div class="mut" style="margin-top:6px;font-weight:600">Seus bilhetes (${c.jogos.length})</div>` + c.jogos.map((j, ji) => {
      const { hits, n } = conferir(c, j, mostradas);
      let res = '';
      if (oficialCompleto && j.conferencia) {
        const v = j.conferencia;
        if (v.premiado) res = `<div class="vv-res win">PREMIADO! ${v.acertos} acertos ${v.premio_por_aposta ? '· ' + brl(v.premio_por_aposta) : '· valor sai no rateio da Caixa'}</div>`;
        else if (c.premio_min && v.acertos === c.premio_min - 1) res = `<div class="vv-res quase">QUASE! ${v.acertos} acertos, faltou 1 para premiar</div>`;
        else res = `<div class="vv-res">${v.acertos} acertos · não premiado</div>`;
        if (v.extra_ok) res += `<div class="vv-res win">Acertou o ${c.extra_tipo === 'mes' ? 'Mês da Sorte' : 'Time do Coração'}</div>`;
      } else if (mostradas.length) {
        const falta = c.premio_min ? Math.max(0, c.premio_min - n) : null;
        res = `<div class="vv-res${falta === 0 ? ' win' : ''}"><span class="ac">${n}</span> acerto${n === 1 ? '' : 's'}${prov && mostradas.length >= c.K ? '' : ' até agora'}${falta === 0 ? ' · já premia!' : falta !== null ? ` · faltam ${falta} para premiar` : ''}${manual ? ' <small class="mut">(pelas suas marcações, não oficial)</small>' : prov ? ' <small class="mut">(resultado não oficial)</small>' : ''}</div>`;
      }
      const balls = `<div class="balls" style="--c:${c.cor}">${j.dezenas.map(x => `<span class="ball sm${hits.includes(x) ? ' hit' : ''}">${p2(x)}</span>`).join('')}</div>`;
      return `<div class="vv-bil"><b>${esc(j.nome || 'Bilhete ' + (ji + 1))}</b> ${j.extra ? `<span class="tag">${esc(j.extra)}</span>` : ''}${balls}${res}</div>`;
    }).join('');
  }

  function cartao(c) {
    const k = chave(c), hora = new Date(c.hora_ms), hh = hora.getHours() + 'h';
    let st = '', corpo = '';
    if (c.status === 'aguardando') {
      st = `<span class="vv-pill">Aguardando</span>${c.estimativa ? `<span>Prêmio estimado ${brl(c.estimativa)}</span>` : ''}`;
      corpo += `<div class="cd" data-alvo="${c.hora_ms}"><small>Sorteio às ${hh}</small><b></b></div>`;
    } else if (c.status === 'sorteando') {
      const vg = c.vigia;
      st = `<span class="vv-pill on">AO VIVO</span><span>Consultando a Caixa a cada ${V.d.consulta_seg} s${vg && vg.ultima ? ` · última consulta ${hm(vg.ultima)} (${vg.consultas}ª)` : ''}</span>`;
      if (vg && vg.erro) st += `<span style="color:var(--warn)" title="${esc(vg.erro)}">a última consulta não teve resposta; tentando de novo</span>`;
      else if (vg && vg.concurso_api && vg.concurso_api < c.concurso) st += `<span>a Caixa ainda mostra o concurso ${vg.concurso_api}; o ${c.concurso} aparece assim que for publicado</span>`;
    } else if (c.status === 'provisorio') {
      st = `<span class="vv-pill on">NÃO OFICIAL</span><span>confirmado por ${c.resultado.fontes.length} fontes (${esc(c.resultado.fontes.join(' e '))}) · a Caixa ainda não publicou; o app continua consultando e troca pelo oficial</span>`;
    } else {
      st = `<span class="vv-pill ok">Resultado oficial</span><span>Caixa · visto pelo app às ${hm(c.resultado.detectado_em)}</span>`;
    }

    // bolas na tela
    const manual = c.manual ? c.manual.bolas : [];
    let mostradas = [], oficialCompleto = false, ehManual = false;
    if (c.fontes && c.fontes.length) {
      const cor = e => e === 'achou' || e === 'publicou' ? 'var(--ok)' : 'var(--mut)';
      st += `<div style="flex-basis:100%;font-size:12.5px">Fontes: ${c.fontes.map(f => `<span style="color:${cor(f.estado)}">${esc(f.nome)}: ${esc(f.estado)}</span>`).join(' · ')}</div>`;
    }
    const prov = c.status === 'provisorio';
    if (c.status === 'publicado' || prov) {
      const seq = sequencia(c), n = V.rev[k] ?? seq.length;
      mostradas = seq.slice(0, n); oficialCompleto = n >= seq.length;
      if (c.slug === 'federal') {
        corpo += `<div class="vv-fed">${seq.map((b, i) => `<div class="${i < n ? '' : 'vazia'}"><small>${i + 1}º prêmio</small>${i < n ? `<span class="${i === n - 1 && !oficialCompleto ? 'nova' : ''}">${esc(b)}</span>` : '• • • • •'}</div>`).join('')}</div>`;
      } else {
        corpo += `<div class="vv-bolas" style="--c:${c.cor}">${seq.map((b, i) => i < n ? `<span class="ball hit${i === n - 1 && !oficialCompleto ? ' nova' : ''}">${p2(b)}</span>` : `<span class="ball vazia">··</span>`).join('')}</div>`;
        corpo += `<div class="vv-aviso">${c.resultado.ordem ? 'Na ordem em que as bolas saíram do globo.' : 'A fonte não informou a ordem do sorteio; dezenas em ordem crescente.'}</div>`;
      }
      if (oficialCompleto && !prov) {
        const r = c.resultado;
        if (r.extra) corpo += `<div style="margin-top:8px"><span class="tag" style="font-size:15px">${c.extra_tipo === 'mes' ? 'Mês da Sorte' : 'Time do Coração'}: ${esc(r.extra)}</span></div>`;
        const f = (r.rateio || [])[0];
        if (f && c.slug !== 'federal') corpo += `<div class="vv-aviso">${esc(f.faixa)}: ${f.ganhadores ? `${f.ganhadores} ganhador(es) · ${brl(f.premio)}` : 'ninguém acertou' + (r.acumulou ? ' · acumulou' : '')}</div>`;
        corpo += `<div class="vv-acoes"><button type="button" data-vv-rever="${k}">Rever o sorteio ${c.slug === 'federal' ? 'prêmio por prêmio' : 'bola por bola'}</button></div>`;
        if (manual.length && c.slug !== 'federal') {
          const of = new Set(seq), certas = manual.filter(x => of.has(x)), erradas = manual.filter(x => !of.has(x));
          corpo += `<div class="vv-cmp" style="--c:${c.cor}">${erradas.length ? `Suas marcações tiveram diferença do oficial: você marcou ${erradas.map(p2).join(', ')}, que não saíram. A conferência acima é a oficial.` : `Suas ${certas.length} marcações batem com o resultado oficial.`}</div>`;
        }
      }
    } else if (c.slug !== 'federal') {
      // marcação manual enquanto assiste
      mostradas = manual; ehManual = manual.length > 0;
      corpo += `<div class="vv-bolas" style="--c:${c.cor}">${Array.from({ length: c.K }, (_, i) => i < manual.length ? `<span class="ball man${i === manual.length - 1 ? ' nova' : ''}">${p2(manual[i])}</span>` : `<span class="ball vazia">··</span>`).join('')}</div>`;
      const ab = V.aberto[k] ?? (c.status === 'sorteando');
      corpo += `<div class="vv-acoes"><button type="button" class="${ab ? '' : 'pri'}" data-vv-abre="${k}">${ab ? 'Esconder volante' : 'Marcar as bolas que saírem'}</button>${manual.length ? `<button type="button" data-vv-desfaz="${k}">Desfazer última</button><button type="button" data-vv-limpa="${k}">Limpar</button>` : ''}</div>`;
      if (ab) {
        const sel = new Set(manual), nums = [];
        for (let x = c.lo; x <= c.hi; x++) nums.push(x);
        corpo += `<div class="vv-vol" style="--c:${c.cor}">${nums.map(x => `<button type="button" aria-pressed="${sel.has(x)}" data-vv-b="${k}:${x}">${p2(x)}</button>`).join('')}</div>
          <div class="vv-aviso">Toque em cada dezena assim que ela aparecer na transmissão (${manual.length} de ${c.K}). Tocar de novo desmarca. Isso só serve para conferir na hora: quando a Caixa publicar, o resultado oficial substitui as suas marcações.</div>`;
      }
    } else {
      corpo += `<div class="vv-aviso">A Federal aparece aqui assim que a Caixa publicar os 5 prêmios. Seus bilhetes são conferidos automaticamente.</div>`;
    }
    if (prov && oficialCompleto) corpo += `<div class="vv-acoes"><button type="button" data-vv-rever="${k}">Rever bola por bola</button></div>`;
    if (c.slug !== 'federal') corpo += bilhetes(c, mostradas, oficialCompleto && !prov, ehManual, prov);
    else if (c.jogos.length) {
      corpo += `<div class="mut" style="margin-top:6px;font-weight:600">Seus bilhetes (${c.jogos.length})</div>` + c.jogos.map(j => {
        const v = j.conferencia, igual = mostradas.includes(j.bilhete);
        let r = '';
        if (oficialCompleto && v) r = v.premiado ? `<div class="vv-res win">PREMIADO! ${esc(v.melhor)}${v.premio_suas_fracoes ? ' · ' + brl(v.premio_suas_fracoes) : ''}</div>`
          : v.quase ? `<div class="vv-res quase">QUASE! ${esc(v.quase)}</div>` : '<div class="vv-res">não premiado</div>';
        else if (igual) r = '<div class="vv-res win">Saiu o seu número!</div>';
        return `<div class="vv-bil"><b>${esc(j.nome || 'Bilhete')}</b> <span style="font:700 20px 'JetBrains Mono',monospace;letter-spacing:2px">${esc(j.bilhete)}</span> <span class="tag">${j.fracoes} fração(ões)</span>${r}</div>`;
      }).join('');
    }

    return `<div class="card vv" style="--c:${c.cor}"><div class="hd"><b>${esc(c.nome)} · concurso ${c.concurso}</b><span>hoje às ${hh}</span></div>
      <div class="bd"><div class="vv-st">${st}</div>${corpo}</div></div>`;
  }

  function html() {
    let h = `<div class="vv-top"><b style="font-size:18px">Sorteio ao vivo</b>
      <p>A Caixa só publica o resultado depois do sorteio, completo. Enquanto ele acontece, assista à transmissão e marque aqui as bolas que saírem: seus bilhetes são conferidos na hora. Ao mesmo tempo, o app consulta a Caixa a cada 30 segundos. Quando o resultado oficial sai, as dezenas aparecem uma a uma, na ordem do sorteio, e a conferência oficial substitui a sua.</p>
      <div class="lk"><a class="pri" href="https://www.youtube.com/canalcaixa" target="_blank" rel="noopener">▶ Assistir no canal da Caixa</a><a href="https://g1.globo.com/loterias/" target="_blank" rel="noopener">▶ Assistir no g1</a></div></div>`;
    if (V.erro) h += `<div class="alert err">${esc(V.erro)}</div>`;
    if (!V.d) return h + '<div class="empty">Carregando…</div>';
    if (V.d.cards.length) h += `<div class="vv-grid">${V.d.cards.map(cartao).join('')}</div>`;
    else h += `<div class="empty">Nenhum sorteio hoje das loterias acompanhadas.</div>`;
    if (V.d.proximos.length) {
      h += `<h3 style="margin:22px 0 8px">Próximos sorteios</h3><div class="vv-grid" style="grid-template-columns:repeat(auto-fill,minmax(260px,1fr))">` +
        V.d.proximos.map(p => {
          const d = new Date(p.hora_ms);
          return `<div class="card" style="--c:${p.cor}"><div class="hd"><b>${esc(p.nome)}</b><span>${p.concurso}</span></div><div class="bd" style="padding:4px 14px 10px">
            <div class="cd" data-alvo="${p.hora_ms}"><small>${d.toLocaleDateString('pt-BR', { weekday: 'long', day: '2-digit', month: '2-digit' })} às ${d.getHours()}h${p.estimativa ? ' · ' + brl(p.estimativa) : ''}</small><b></b></div></div></div>`;
        }).join('') + '</div>';
    }
    return h;
  }

  async function salvar(c, bolas) {
    c.manual = bolas.length ? { bolas } : null; App.render();   // resposta imediata na tela
    try { V.d = await api('/api/aovivo/marcar', { slug: c.slug, concurso: c.concurso, bolas }); preparar(); App.render(); }
    catch (e) { App.toast(e.message); carregar(); }
  }

  function clique(e) {
    const b = e.target.closest('button'); if (!b || !V.d) return false;
    const d = b.dataset, acha = k => V.d.cards.find(c => chave(c) === k);
    if (d.vvAbre) { const c = acha(d.vvAbre); V.aberto[d.vvAbre] = !(V.aberto[d.vvAbre] ?? (c && c.status === 'sorteando')); App.render(); return true; }
    if (d.vvB) {
      const [s, conc, x] = d.vvB.split(':'), c = acha(s + ':' + conc); if (!c) return true;
      const n = +x, atual = c.manual ? [...c.manual.bolas] : [];
      if (atual.includes(n)) salvar(c, atual.filter(y => y !== n));
      else if (atual.length >= c.K) App.toast(`A ${c.nome} sorteia ${c.K} dezenas. Desmarque uma para trocar.`);
      else salvar(c, [...atual, n]);
      return true;
    }
    if (d.vvDesfaz) { const c = acha(d.vvDesfaz); if (c && c.manual) salvar(c, c.manual.bolas.slice(0, -1)); return true; }
    if (d.vvLimpa) { const c = acha(d.vvLimpa); if (c) salvar(c, []); return true; }
    if (d.vvRever) { V.rev[d.vvRever] = 0; App.render(); animar(); return true; }
    return false;
  }

  window.Vivo = { html, carregar, clique };
})();
