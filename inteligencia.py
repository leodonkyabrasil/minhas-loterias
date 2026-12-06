"""
Central de Inteligencia Estatistica: fila de analises em segundo plano, historico e exportacao CSV.
Modulo separado: nao altera as rotinas de jogos, sugestoes e conferencia.
"""
import csv, io, json, os, queue, threading, time, traceback

import estatistica as E
import loterias as M

ARQ = os.path.join(M.PASTA, "dados", "inteligencia.json")
MAX_DETALHES = 40          # analises completas guardadas (com dados de graficos)
MAX_RESUMOS = 5000         # linhas do historico de analises
AUTO = {"janela": 1000, "sims": 10000, "tempo_max": 180}   # analise automatica a cada concurso novo

FILA = queue.Queue()
ESTADO = {"rodando": None, "progresso": [0, 0], "parar": False, "fila": [], "erro": None, "pendentes": set(),
          "historico": None}   # download de historico em andamento
_lock = threading.RLock()   # reentrante: evita travamento se uma funcao com trava chamar outra
AO_TERMINAR = []   # funcoes chamadas com (slug, analise) quando uma analise termina


def _carregar():
    if os.path.exists(ARQ):
        try:
            with open(ARQ, encoding="utf-8") as f:
                return json.load(f)
        except Exception:
            pass
    return {"resumos": [], "detalhes": {}, "investigacoes": []}


DADOS = _carregar()
DADOS.setdefault("investigacoes", [])

MODELO_FEDERAL = E.ModeloDigitos.versao
ARQ_FEDERAL_ANTIGO = os.path.join(M.PASTA, "dados", "federal_modelo_antigo.json")


def _vigente(r):
    """Resumo feito com o modelo atual? (Federal antes da correcao = modelo 'v1', fica so no historico)."""
    return r["slug"] != "federal" or r.get("modelo") == MODELO_FEDERAL


def indicadores(d, estado=None):
    """Numeros da tabela 'antes x depois' a partir de uma analise completa."""
    if not d:
        return None
    mc = {t["id"]: t["p"] for t in d["mc"]["testes"]}
    return {"id": d.get("id"), "feito_em": d["feito_em"], "n": d["concursos_usados"], "de": d["de_concurso"],
            "ate": d["ate_concurso"], "qui": d["qui"]["estatistica"], "gl": d["qui"]["gl"], "p_qui": d["qui"]["p"],
            "p_auto": d["auto"]["p"], "p_ljung_box": d["auto"]["p_ljung_box"], "p_r1": d["auto"]["p_r1"],
            "p_mc": d["mc"]["p"], "p_mc_chi": mc.get("chi"), "sims": d["mc"]["simulacoes_feitas"],
            "sims_pedidas": d["mc"]["simulacoes_pedidas"], "motor": d["mc"]["motor"],
            "estado": estado or d["cruzamento"]["estado"], "ausentes": d["validacao"]["ausentes"],
            "ausentes_exemplos": d["validacao"].get("ausentes_exemplos", []), "validos": d["validacao"]["validos"],
            "serie": (d.get("graficos") or {}).get("serie_nome"), "modelo": (d.get("modelo") or {}).get("versao", "v1")}


def migrar_federal():
    """Correcao do modelo da Federal: encerra a investigacao aberta como 'erro de modelo' (sem apagar nada)
    e guarda a ultima analise do modelo antigo para a comparacao 'antes x depois'."""
    if DADOS.get("modelo_federal") == MODELO_FEDERAL:
        return
    agora = time.strftime("%Y-%m-%d %H:%M:%S")
    estado_antes = None
    for inv in DADOS["investigacoes"]:
        if inv["slug"] == "federal" and inv["status"] in ("investigacao", "confirmada"):
            estado_antes = inv["status"]
            inv.update(status="erro_modelo", encerrada_em=agora,
                       motivo="Encerrada por erro no modelo de referência: o modelo antigo supunha 100 mil bilhetes com "
                              "algarismos uniformes em todas as posições, mas a Caixa emite quantidades variáveis "
                              "(ex.: 84, 85, 92 e 96 mil) e sorteia de novo números acima da emissão. O desvio vinha do "
                              "1º e 2º algarismos e da série do 1º prêmio, não do sorteio.")
            inv["historico_status"].append([agora, "erro_modelo"])
    for r in DADOS["resumos"]:
        if r["slug"] == "federal" and not r.get("modelo"):
            r["modelo"] = "v1"
    antigos = [d for d in DADOS["detalhes"].values()
               if d["slug"] == "federal" and not d.get("modelo") and str(d["janela_pedida"]) == str(E.JANELA_MAX)]
    for d in DADOS["detalhes"].values():
        if d["slug"] == "federal" and not d.get("modelo"):
            d["modelo_antigo"] = True
    if antigos and not os.path.exists(ARQ_FEDERAL_ANTIGO):
        ult = max(antigos, key=lambda d: d["feito_em"])
        M.gravar_seguro(ARQ_FEDERAL_ANTIGO, json.dumps(ult, ensure_ascii=False))
        DADOS["federal_modelo_antigo"] = indicadores(ult, estado_antes or ult["cruzamento"]["estado"])
    elif not antigos and "federal_modelo_antigo" not in DADOS:
        ult = next((r for r in reversed(DADOS["resumos"]) if r["slug"] == "federal"), None)
        if ult:
            DADOS["federal_modelo_antigo"] = {"id": ult["id"], "feito_em": ult["feito_em"], "n": ult["n"], "de": ult["de"],
                                              "ate": ult["ate"], "p_qui": ult["p_qui"], "p_auto": ult["p_auto"],
                                              "p_mc": ult["p_mc"], "sims": ult["sims"], "estado": estado_antes or ult["classe"],
                                              "modelo": "v1"}
    DADOS["modelo_federal"] = MODELO_FEDERAL
    DADOS["modelo_federal_em"] = agora
    _salvar()


def comparacao_federal():
    antes = DADOS.get("federal_modelo_antigo")
    if not antes:
        return None
    with _lock:
        novos = [d for d in DADOS["detalhes"].values() if d["slug"] == "federal" and (d.get("modelo") or {}).get("versao") == MODELO_FEDERAL
                 and str(d["janela_pedida"]) == str(E.JANELA_MAX)]
    depois = indicadores(max(novos, key=lambda d: d["feito_em"]), estado_geral("federal")) if novos else None
    return {"antes": antes, "depois": depois, "corrigido_em": DADOS.get("modelo_federal_em")}


def _salvar():
    M.gravar_seguro(ARQ, json.dumps(DADOS, ensure_ascii=False))


def modalidades():
    out = {s: {"nome": c["nome"], "cor": c["cor"], "modo": "dezenas"} for s, c in M.JOGOS.items()}
    out["federal"] = {"nome": "Federal", "cor": "#1f4e9c", "modo": "digitos"}
    return out


def _cfg(slug):
    return M.FEDERAL if slug == "federal" else M.JOGOS[slug]


def resultados_de(db, slug):
    L = (db["loterias"].get(slug) or {}).get("resultados") or {}
    return [(int(c), r["dezenas"]) for c, r in sorted(L.items(), key=lambda kv: int(kv[0]))]


def enfileirar(job):
    """job: dict(slug, janela, sims, semente, tempo_max, origem)."""
    ESTADO["fila"].append(f"{modalidades()[job['slug']]['nome']} ({job['origem']})")
    FILA.put(job)


def trabalhador(get_db, lock_db):
    while True:
        job = FILA.get()
        nome = modalidades()[job["slug"]]["nome"]
        if ESTADO["fila"]:
            ESTADO["fila"].pop(0)
        ESTADO["pendentes"].discard(job["slug"])
        ESTADO.update(rodando=f"{nome} · {job['origem']}", progresso=[0, int(job["sims"])], parar=False, erro=None)
        try:
            with lock_db:
                res = resultados_de(get_db(), job["slug"])
            def prog(f, t):
                ESTADO["progresso"] = [f, t]
            out = E.analisar(job["slug"], nome, _cfg(job["slug"]), res, job.get("janela") or E.JANELA_MAX,
                             int(job.get("sims") or 10000), job.get("semente"), float(job.get("tempo_max") or 600),
                             prog, lambda: ESTADO["parar"])
            if out.get("erro"):
                ESTADO["erro"] = f"{nome}: {out['erro']}"
            else:
                out["origem"] = job["origem"]
                rid = f"{job['slug']}-{int(time.time() * 1000)}"
                out["id"] = rid
                with _lock:
                    DADOS["detalhes"][rid] = out
                    DADOS["resumos"].append(resumo(out))
                    if str(job.get("janela") or E.JANELA_MAX) == str(E.JANELA_MAX):   # so a janela padrao abre/confere investigacoes
                        atualizar_investigacoes(job["slug"], out, res)
                    DADOS["resumos"] = DADOS["resumos"][-MAX_RESUMOS:]
                    for velho in [r for r in list(DADOS["detalhes"])][:-MAX_DETALHES]:
                        DADOS["detalhes"].pop(velho, None)
                    _salvar()
                for fn in AO_TERMINAR:
                    try:
                        fn(job["slug"], out)
                    except Exception:
                        traceback.print_exc()
        except Exception as e:
            ESTADO["erro"] = f"{nome}: {e}"
            traceback.print_exc()
        finally:
            ESTADO.update(rodando=None, progresso=[0, 0])


def resumo(o):
    return {"id": o["id"], "slug": o["slug"], "nome": o["nome"], "feito_em": o["feito_em"], "origem": o.get("origem"),
            "janela": o["janela_pedida"], "n": o["concursos_usados"], "de": o["de_concurso"], "ate": o["ate_concurso"],
            "sims": o["mc"]["simulacoes_feitas"], "semente": o["mc"]["semente"], "motor": o["mc"]["motor"],
            "segundos": o["mc"]["segundos"], "p_qui": o["qui"]["p"], "p_auto": o["auto"]["p"], "p_mc": o["mc"]["p"],
            "classe": o["cruzamento"]["classe"], "assinatura": o.get("assinatura"),
            "modelo": (o.get("modelo") or {}).get("versao")}


# ------------------------------------------------------------------ investigacoes e confirmacao independente
def _abertas(slug):
    return [x for x in DADOS["investigacoes"] if x["slug"] == slug and x["status"] in ("investigacao", "confirmada")]


def atualizar_investigacoes(slug, out, resultados):
    """Abre uma investigacao quando a analise da janela padrao entra em 'investigacao' e, a cada analise,
    testa a hipotese registrada SO com concursos posteriores (dados independentes)."""
    agora = time.strftime("%Y-%m-%d %H:%M:%S")
    abertas = _abertas(slug)
    h = dict(out["hipoteses"])
    fam = list(out["cruzamento"]["familias_rejeitadas"])
    # partes da hipotese que ja foram testadas e normalizadas, com a janela ainda contendo concursos daquela descoberta
    sobrepostas = [x for x in DADOS["investigacoes"] if x["slug"] == slug and x["status"] == "normalizada"
                   and out["de_concurso"] <= x["origem_ate"]]
    freq = lambda g: (bool(g.get("frequencia")), tuple(sorted(g.get("acima", []))), tuple(sorted(g.get("abaixo", []))))
    dep = lambda g: tuple(sorted(g.get("dependencia", [])))
    if h.get("frequencia") and any(freq(x["hipotese"]) == freq(h) for x in sobrepostas):
        h.update(frequencia=False, acima=[], abaixo=[]); fam = [f for f in fam if f != "frequencia"]
    if h.get("dependencia") and any(dep(x["hipotese"]) == dep(h) for x in sobrepostas):
        h["dependencia"] = []; fam = [f for f in fam if f != "dependencia"]
    if out["cruzamento"]["estado"] == "investigacao" and not abertas and (h.get("frequencia") or h.get("dependencia")):
        DADOS["investigacoes"].append({
            "id": f"inv-{slug}-{int(time.time())}", "slug": slug, "nome": out["nome"], "aberta_em": agora,
            "origem_de": out["de_concurso"], "origem_ate": out["ate_concurso"], "n_origem": out["concursos_usados"],
            "analise_id": out["id"], "familias": fam, "hipotese": h,
            "status": "investigacao", "fase": "confirmacao", "base_ate": out["ate_concurso"], "verificacoes": [],
            "reconfirmacoes": 0, "novos_disponiveis": 0, "historico_status": [[agora, "investigacao"]]})
        return
    for inv in abertas:
        novos = [(c, s_) for c, s_ in resultados if c > inv["base_ate"]]
        inv["novos_disponiveis"] = len(novos)
        feitos = {v["marco"] for v in inv["verificacoes"] if v["fase"] == inv["fase"] and v["base_ate"] == inv["base_ate"]}
        for marco in E.VERIFICACOES:
            if len(novos) < marco or marco in feitos:
                continue
            r = E.confirmar(slug, _cfg(slug), novos[:marco], inv["hipotese"])
            r.update(marco=marco, fase=inv["fase"], base_ate=inv["base_ate"], em=agora)
            inv["verificacoes"].append(r)
            if r["p"] < E.ALFA_VERIFICACAO:          # confirmado em dados que nao participaram da descoberta
                if inv["status"] == "confirmada":
                    inv["reconfirmacoes"] += 1
                inv.update(status="confirmada", fase="monitoramento", base_ate=r["ate"])
                inv["historico_status"].append([agora, "confirmada"])
                break
            if r["p"] >= 0.5 or marco == E.VERIFICACOES[-1]:   # efeito ausente/oposto, ou ultima verificacao sem confirmar
                inv.update(status="normalizada")
                inv["historico_status"].append([agora, "normalizada"])
                break


def estado_geral(slug):
    with _lock:
        invs = [x for x in DADOS["investigacoes"] if x["slug"] == slug]
        cur = next((r for r in reversed(DADOS["resumos"]) if r["slug"] == slug and str(r["janela"]) == str(E.JANELA_MAX)
                    and _vigente(r)), None)
    atual = (cur or {}).get("classe")
    atual = {"compativel": "normal", "insuficiente": "observacao", "divergencia": "investigacao", "anormalidade": "investigacao"}.get(atual, atual)
    ult = invs[-1] if invs else None
    if ult and ult["status"] == "confirmada":
        return "confirmacao"
    if ult and ult["status"] == "investigacao":
        return "investigacao"
    if ult and ult["status"] == "normalizada":
        return "normalizacao"   # a janela pode ainda mostrar o desvio antigo, mas ele nao se repetiu em dados novos
    return atual or "sem_analise"


def checar_mudancas(get_db, lock_db, origem="base alterada"):
    """Enfileira analise automatica de toda modalidade cuja base (janela padrao) mudou desde a ultima analise:
    concurso novo, concurso antigo baixado, resultado corrigido ou registro duplicado removido."""
    for slug in modalidades():
        with lock_db:
            res = resultados_de(get_db(), slug)
        if len(res) < 10 or slug in ESTADO["pendentes"]:
            continue
        sig, _ = E.assinatura_base(res, _cfg(slug))
        with _lock:
            ult = next((r for r in reversed(DADOS["resumos"]) if r["slug"] == slug and str(r["janela"]) == str(E.JANELA_MAX)), None)
        if not ult or ult.get("assinatura") != sig:
            ESTADO["pendentes"].add(slug)
            enfileirar(dict(AUTO, slug=slug, origem=f"automática · {origem}"))


def para_sugestao(a):
    """So informacao para a aba de sugestoes. A sugestao NAO usa anomalias como recomendacao de aposta."""
    if not a or a.get("modo") != "dezenas":
        return None
    return {"id": a["id"], "estado": estado_geral(a["slug"]), "n": a["concursos_usados"], "feito_em": a["feito_em"]}


def ultimo_resumo(slug):
    with _lock:
        r = [x for x in DADOS["resumos"] if x["slug"] == slug]
    return r[-1] if r else None


def detalhe(slug=None, rid=None):
    with _lock:
        if rid and rid in DADOS["detalhes"]:
            return DADOS["detalhes"][rid]
        if rid and rid == (DADOS.get("federal_modelo_antigo") or {}).get("id") and os.path.exists(ARQ_FEDERAL_ANTIGO):
            with open(ARQ_FEDERAL_ANTIGO, encoding="utf-8") as f:
                d = json.load(f)
            d["modelo_antigo"] = True
            return d
        cand = [d for d in DADOS["detalhes"].values() if d["slug"] == slug and not d.get("modelo_antigo")]
        return max(cand, key=lambda d: d["feito_em"]) if cand else None


def estado_publico(db, slug):
    with _lock:
        hist = [r for r in DADOS["resumos"] if r["slug"] == slug][-200:]
    L = (db["loterias"].get(slug) or {})
    res = L.get("resultados") or {}
    ks = sorted(int(c) for c in res)
    return {"modalidades": modalidades(), "rodando": ESTADO["rodando"], "progresso": ESTADO["progresso"],
            "fila": ESTADO["fila"], "erro": ESTADO["erro"], "historico_download": ESTADO["historico"],
            "numpy": E.np is not None, "janela_max": E.JANELA_MAX,
            "base": {"guardados": len(ks), "primeiro": ks[0] if ks else None, "ultimo": ks[-1] if ks else None,
                     "na_analise": min(len(ks), E.JANELA_MAX)},
            "historico": list(reversed(hist)), "atual": detalhe(slug), "estado_geral": estado_geral(slug),
            "investigacoes": [x for x in reversed(DADOS["investigacoes"]) if x["slug"] == slug][:20],
            "verificacoes": E.VERIFICACOES, "alfa_verificacao": E.ALFA_VERIFICACAO,
            "comparacao_federal": comparacao_federal() if slug == "federal" else None,
            "falhas_download": (DADOS.get("falhas_download") or {}).get(slug)}


# ------------------------------------------------------------------ CSV
def csv_de(rid, tipo):
    d = detalhe(rid=rid)
    if not d:
        return None, None
    buf = io.StringIO(); w = csv.writer(buf, delimiter=";")
    nome = f"inteligencia_{d['slug']}_{d['ate_concurso']}_{tipo}.csv"
    if tipo == "numeros":
        w.writerow(["numero", "observada", "esperada", "z", "p", "p_bonferroni", "p_fdr", "ic95_inf", "ic95_sup"])
        for c in d["qui"]["categorias"]:
            w.writerow([c["rotulo"], c["obs"], c["esp"], c["z"], c["p"], c["p_bonf"], c["p_fdr"], c["ic95"][0], c["ic95"][1]])
    elif tipo == "historico":
        w.writerow(["id", "modalidade", "feito_em", "origem", "concursos", "de", "ate", "simulacoes", "semente",
                    "p_qui", "p_autocorrelacao", "p_monte_carlo", "classificacao"])
        with _lock:
            for r in DADOS["resumos"]:
                if r["slug"] == d["slug"]:
                    w.writerow([r["id"], r["nome"], r["feito_em"], r["origem"], r["n"], r["de"], r["ate"], r["sims"],
                                r["semente"], f"{r['p_qui']:.6f}", f"{r['p_auto']:.6f}", f"{r['p_mc']:.6f}", r["classe"]])
    else:  # resumo
        w.writerow(["campo", "valor"])
        for k, v in [("modalidade", d["nome"]), ("feito_em", d["feito_em"]), ("concursos_reais", d["concursos_usados"]),
                     ("de_concurso", d["de_concurso"]), ("ate_concurso", d["ate_concurso"]),
                     ("simulacoes_monte_carlo", d["mc"]["simulacoes_feitas"]), ("semente", d["mc"]["semente"]),
                     ("qui_quadrado", d["qui"]["estatistica"]), ("gl", d["qui"]["gl"]), ("p_qui", d["qui"]["p"]),
                     ("r1", d["auto"]["r1"]), ("ljung_box", d["auto"]["ljung_box"]), ("p_ljung_box", d["auto"]["p_ljung_box"]),
                     ("repeticao_media", d["auto"]["repeticao_media"]), ("repeticao_esperada", d["auto"]["repeticao_esperada"]),
                     ("p_autocorrelacao_motor", d["auto"]["p"]), ("p_monte_carlo_global", d["mc"]["p"]),
                     ("classificacao", d["cruzamento"]["texto"])]:
            w.writerow([k, v])
        w.writerow([]); w.writerow(["teste_monte_carlo", "observado", "p_empirico", "ic95_inf", "ic95_sup", "ref_2_5", "ref_mediana", "ref_97_5"])
        for t in d["mc"]["testes"]:
            w.writerow([t["nome"], t["observado"], f"{t['p']:.6f}", t["ic95_p"][0], t["ic95_p"][1],
                        t["referencia"]["p2_5"], t["referencia"]["mediana"], t["referencia"]["p97_5"]])
    return nome, "﻿" + buf.getvalue()   # BOM: o Excel abre com acentos certos


# ------------------------------------------------------------------ download de historico
def baixar_historico(db, lock_db, salvar, slug, alvo, lacunas=False):
    if ESTADO["historico"]:
        return
    nome = modalidades()[slug]["nome"]
    ESTADO["historico"] = {"slug": slug, "nome": nome, "feitos": 0, "total": 0, "parar": False}
    def prog(i, t):
        ESTADO["historico"].update(feitos=i, total=t)
    cont = {"n": 0}
    def gravar(r):
        with lock_db:
            M.guardar_resultado(M.lot(db(), slug), r, slug)
            cont["n"] += 1
            if cont["n"] % 25 == 0:
                salvar()
    try:
        with lock_db:
            L = M.lot(db(), slug)
        falhas, lista = [], None
        if lacunas:   # buracos entre o primeiro e o ultimo concurso guardado
            with lock_db:
                ks = sorted(int(c) for c in L["resultados"])
            tem = set(ks)
            lista = [c for c in range(ks[-1], ks[0] - 1, -1) if c not in tem] if ks else []
        n = M.baixar_historico(L, slug, int(alvo), progresso=prog, parar=lambda: ESTADO["historico"]["parar"],
                               ao_salvar=gravar, falhas=falhas, lista=lista)
        with lock_db:
            salvar()
        with _lock:
            DADOS.setdefault("falhas_download", {})[slug] = {
                "em": time.strftime("%Y-%m-%d %H:%M:%S"), "baixados": n, "quantidade": len(falhas),
                "concursos": [[c, str(m)[:160]] for c, m in falhas[:60]]}
            _salvar()
        if n:
            checar_mudancas(db, lock_db, origem=f"após baixar {n} concursos")
    except Exception as e:
        ESTADO["erro"] = f"Histórico {nome}: {e}"
        traceback.print_exc()
    finally:
        ESTADO["historico"] = None


# ------------------------------------------------------------------ pacote para analise por IA
def _p(x):
    return "—" if not isinstance(x, (int, float)) else ("< 0,0001" if x < 0.0001 else f"{x:.4f}".replace(".", ","))


def _n(x, d=3):
    return "—" if not isinstance(x, (int, float)) else f"{x:,.{d}f}".replace(",", "X").replace(".", ",").replace("X", ".")


NOMES_ESTADO = {"normal": "Normal", "observacao": "Observação", "investigacao": "Investigação",
                "confirmacao": "Confirmação independente", "normalizacao": "Normalização (não reproduzido)", "sem_analise": "Sem análise",
                "erro_modelo": "Encerrada por erro de modelo",
                "compativel": "Normal", "insuficiente": "Observação", "divergencia": "Investigação", "anormalidade": "Investigação"}


def relatorio_md(d, imagens, base=None):
    slug = d["slug"]; eg = estado_geral(slug)
    with _lock:
        invs = [x for x in DADOS["investigacoes"] if x["slug"] == slug]
        hist = [r for r in DADOS["resumos"] if r["slug"] == slug][-60:]
    q, au, mc, cr, v = d["qui"], d["auto"], d["mc"], d["cruzamento"], d["validacao"]
    L = []
    w = L.append
    w(f"# Relatório da Inteligência Estatística · {d['nome']}")
    w("")
    w("## Como usar este pacote (leia antes de analisar)")
    w("- Este pacote audita se os sorteios se comportam como acaso. **Não é previsão** e não indica números com mais chance.")
    w("- `analise_completa.json` tem todos os números do painel; as imagens em `graficos/` trazem título, legenda, metodologia e período.")
    w("- Análises seguidas compartilham até 999 concursos (janela rolante de 1.000). Repetições do mesmo alarme **não** são confirmações independentes.")
    w("- Motor 01 e Monte Carlo usam as mesmas contagens; Motor 02 e Monte Carlo usam a mesma série. A decisão é por família de testes.")
    w("- Sugestão de pedido para a IA: *\"Avalie se há evidência estatística de que os sorteios não são aleatórios, considerando correções para múltiplos testes, tamanho da amostra e a diferença entre desvio no passado e confirmação em dados independentes. Não sugira números.\"*")
    w("")
    w("## Identificação")
    w(f"- Modalidade: **{d['nome']}** ({'dígitos da Federal' if d['modo'] == 'digitos' else 'dezenas'})")
    w(f"- Análise feita em: {d['feito_em']} · origem: {d.get('origem', '—')} · id: `{d['id']}`")
    w(f"- Concursos reais analisados: **{d['concursos_usados']}** (do {d['de_concurso']} ao {d['ate_concurso']}); guardados na base: {d['guardados']}")
    w(f"- Monte Carlo: {mc['simulacoes_feitas']:,} de {mc['simulacoes_pedidas']:,} simulações · semente {mc['semente']} · {mc['segundos']} s · motor {mc['motor']}".replace(",", "."))
    w(f"- Assinatura da base: `{d.get('assinatura', '—')}`")
    w(f"- Validação: {v['validos']} válidos · {len(v['invalidos'])} inválidos · {len(v['duplicados'])} duplicados · {v['ausentes']} ausentes")
    w("")
    if d.get("modelo_antigo"):
        w("> **Atenção: análise feita com o modelo antigo da Federal (v1), que foi corrigido.** Ela supunha algarismos uniformes "
          "em todas as posições; os resultados de frequência e autocorrelação desta análise não são válidos.")
        w("")
    if d.get("modelo"):
        mo = d["modelo"]
        w("## Modelo de referência da Federal")
        w(f"- Versão: `{mo['versao']}` · posições analisadas: {', '.join(map(str, mo['posicoes_analisadas']))} · excluídas: {mo['excluidas']}")
        w(f"- Série da autocorrelação: {mo['serie']}")
        w(f"- Motivo: {mo['motivo']}")
        cf = comparacao_federal()
        if cf and cf.get("antes"):
            a = cf["antes"]; dp = cf.get("depois") or {}
            linha = lambda nome, k, fmt: w(f"| {nome} | {fmt(a.get(k))} | {fmt(dp.get(k))} |")
            fp = lambda x: "—" if x is None else _p(x)
            fn = lambda x: "—" if x is None else _n(x, 3)
            fi = lambda x: "—" if x is None else str(x)
            w("")
            w("| Indicador | Modelo antigo | Modelo corrigido |")
            w("|---|---|---|")
            linha("Qui-quadrado", "qui", fn); linha("Graus de liberdade", "gl", fi); linha("p do qui-quadrado", "p_qui", fp)
            linha("p da autocorrelação (motor)", "p_auto", fp); linha("p do Ljung-Box", "p_ljung_box", fp)
            linha("p do Monte Carlo", "p_mc", fp); linha("Simulações", "sims", fi)
            linha("Estado da evidência", "estado", lambda x: NOMES_ESTADO.get(x, x) if x else "—")
            linha("Concursos ausentes", "ausentes", fi)
        w("")
    if base:
        u, pr = base.get("ultimo"), base.get("proximo") or {}
        w("## Sorteios incluídos neste pacote")
        w(f"- `sorteios.csv` e `analise_completa.json` → `sorteios`: os {len(base['sorteios'])} concursos usados na análise, em ordem, com data e dezenas"
          + (" (bilhetes dos 5 prêmios na Federal)" if d["modo"] == "digitos" else "") + ". Use-os para medir pares/ímpares, faixas, sequências, atrasos e repetições com dados observados.")
        if u:
            w(f"- Último resultado guardado: concurso **{u['concurso']}** ({u.get('data') or 'data não informada'}): {' '.join(str(x) if isinstance(x, str) else f'{x:02d}' for x in u['dezenas'])}"
              + (f" · {u['extra']}" if u.get("extra") else ""))
        if pr.get("concurso"):
            w(f"- Próximo concurso informado pela Caixa: **{pr['concurso']}**" + (f" em {pr['data']}" if pr.get("data") else ""))
        w("- Preços das apostas não são exportados: confira os valores atuais no app ou site Loterias Caixa.")
        w("")
    w("## Estado da evidência")
    w(f"- **Estado geral da modalidade: {NOMES_ESTADO.get(eg, eg)}**")
    w(f"- Análise atual: {cr['texto']}")
    if cr.get("familias"):
        w(f"- Famílias (limite p < {_n(cr['limite_familia'], 3)}): frequência p = {_p(cr['familias']['frequencia'])} · dependência p = {_p(cr['familias']['dependencia'])}")
    w(f"- {cr.get('independencia', '')}")
    w(f"- {cr['aviso']}")
    w("")
    w("## Motor 01 · Qui-quadrado (frequências)")
    w(f"- χ² ajustado = {_n(q['estatistica'], 3)} · gl = {q['gl']} · p = {_p(q['p'])}")
    w(f"- Esperado por categoria = {_n(q['esperado_por_numero'], 3)} · maior desvio z = {_n(q['maior_desvio_z'], 3)}")
    w(f"- Fora após Bonferroni: {', '.join(q['numeros_fora_bonferroni']) or 'nenhum'} · fora após FDR: {', '.join(q['numeros_fora_fdr']) or 'nenhum'}")
    for c in q["condicoes"]:
        w(f"- Condição: {c}")
    w("")
    w("| Número | Observada | Esperada | z | p | p Bonferroni | p FDR | IC95% |")
    w("|---|---:|---:|---:|---:|---:|---:|---|")
    for c in q["categorias"]:
        w(f"| {c['rotulo']} | {c['obs']} | {_n(c['esp'], 2)} | {_n(c['z'], 3)} | {_p(c['p'])} | {_p(c['p_bonf'])} | {_p(c['p_fdr'])} | {_n(c['ic95'][0], 1)}–{_n(c['ic95'][1], 1)} |")
    w("")
    w("## Motor 02 · Autocorrelação (dependência entre concursos)")
    w(f"- r1 = {_n(au['r1'], 4)} (p = {_p(au['p_r1'])}) · faixa 95% = ±{_n(au['banda95'], 4)}")
    w(f"- Ljung-Box (lags 1–{au['lags']}) Q = {_n(au['ljung_box'], 3)} · p = {_p(au['p_ljung_box'])} · lags significativos (Bonferroni): {au['lags_significativos'] or 'nenhum'}")
    w(f"- Repetição média = {_n(au['repeticao_media'], 4)} · esperada = {_n(au['repeticao_esperada'], 4)} · z = {_n(au['z_repeticao'], 3)} · p = {_p(au['p_repeticao'])}")
    if au.get("comparacao_metades"):
        cm = au["comparacao_metades"]
        w(f"- r1 1ª metade = {_n(cm['r1_primeira_metade'], 4)} × 2ª metade = {_n(cm['r1_segunda_metade'], 4)} · z Fisher = {_n(cm['z'], 3)} · p = {_p(cm['p'])}")
    w(f"- p do motor = {_p(au['p'])} ({au['nota_p']})")
    w(f"- FAC (lag: r): " + ", ".join(f"{k + 1}: {_n(r, 4)}" for k, r in enumerate(au["fac"])))
    if au["evolucao_r1"]:
        w(f"- Evolução de r1 em janelas de {au['janela_evolucao']} concursos (fim da janela: r1): " + ", ".join(f"{e['fim']}: {_n(e['r1'], 3)}" for e in au["evolucao_r1"]))
    w("")
    w("## Motor 03 · Monte Carlo")
    w(f"- p global = {_p(mc['p'])} ({mc['nota_p']}) · interrompido pelo tempo: {'sim' if mc['interrompido_por_tempo'] else 'não'}")
    w("")
    w("| Teste | Observado | p empírico | IC95% do p | Referência 2,5% | Mediana | 97,5% |")
    w("|---|---:|---:|---|---:|---:|---:|")
    for t in mc["testes"]:
        r = t["referencia"]
        w(f"| {t['nome']} | {_n(t['observado'], 4)} | {_p(t['p'])} | {_p(t['ic95_p'][0])}–{_p(t['ic95_p'][1])} | {_n(r['p2_5'], 4)} | {_n(r['mediana'], 4)} | {_n(r['p97_5'], 4)} |")
    w("")
    g = d["graficos"]
    w("## Comparação entre tamanhos de amostra (testes analíticos)")
    w("| Últimos n | p Qui-quadrado | p Ljung-Box | p Repetição |")
    w("|---:|---:|---:|---:|")
    for o in g["tamanhos_amostra"]:
        w(f"| {o['n']} | {_p(o['p_qui'])} | {_p(o['p_ljung_box'])} | {_p(o['p_repeticao'])} |")
    w("")
    w(f"## Série analisada ({g['serie_nome']})")
    w(f"- Média teórica = {_n(g['convergencia']['teorica'], 3)} · média acumulada final = {_n(g['convergencia']['pontos'][-1]['m'], 3)} "
      f"(funil 95% no fim: {_n(g['convergencia']['pontos'][-1]['lo'], 2)}–{_n(g['convergencia']['pontos'][-1]['hi'], 2)})")
    mm = g["medias_moveis"]
    if mm["pontos"]:
        vals = [p["m"] for p in mm["pontos"]]
        fora = sum(1 for x in vals if abs(x - mm["teorica"]) > mm["banda"])
        w(f"- Média móvel ({mm['janela']} concursos): mín {_n(min(vals), 2)} · máx {_n(max(vals), 2)} · {fora} de {len(vals)} pontos fora da faixa ±{_n(mm['banda'], 2)}")
    mc_ = g["mapa_calor"]
    w(f"- Mapa de calor: {mc_['blocos']} blocos de ~{_n(mc_['concursos_por_bloco'], 0)} concursos; |z| ≥ 3 em " +
      str(sum(1 for row in mc_["z"] for z in row if abs(z) >= 3)) + f" de {mc_['blocos'] * len(mc_['rotulos'])} células")
    w("")
    w("## Investigações e confirmação independente")
    if not invs:
        w("- Nenhuma investigação registrada para esta modalidade.")
    for inv in invs:
        h = inv["hipotese"]; rot = h.get("rotulos", {})
        nums = [f"{rot.get(str(i), rot.get(i, i))}↑" for i in h.get("acima", [])] + [f"{rot.get(str(i), rot.get(i, i))}↓" for i in h.get("abaixo", [])]
        w(f"### {inv['id']} · status **{inv['status']}** · aberta em {inv['aberta_em']}")
        w(f"- Origem: concursos {inv['origem_de']}–{inv['origem_ate']} (n {inv['n_origem']}) · famílias: {', '.join(inv['familias'])}")
        w(f"- Hipótese registrada: {' '.join(nums) or ('frequência global' if h.get('frequencia') else '—')}"
          + (f" · dependência: {', '.join(h['dependencia'])}" if h.get("dependencia") else ""))
        if inv.get("motivo"):
            w(f"- **Encerrada em {inv.get('encerrada_em')}:** {inv['motivo']}")
        w(f"- Dados independentes disponíveis: {inv['novos_disponiveis']} concursos após {inv['base_ate']} · reconfirmações: {inv['reconfirmacoes']}")
        for vv in inv["verificacoes"]:
            w(f"  - {vv['fase']} com {vv['marco']} concursos novos ({vv.get('de')}–{vv.get('ate')}): p = {_p(vv['p'])} · " +
              "; ".join(f"{t['teste']} p={_p(t['p'])}" for t in vv["testes"]))
    w(f"- Regra: verificações com {', '.join(map(str, E.VERIFICACOES))} concursos posteriores; confirma com p < {_n(E.ALFA_VERIFICACAO, 4)}; normaliza com p ≥ 0,5 ou se a última verificação não confirmar.")
    w("")
    w("## Histórico das análises desta modalidade (mais recentes por último)")
    w("| Data | Origem | n | Até | Simulações | Semente | p χ² | p Autocorr. | p MC | Estado |")
    w("|---|---|---:|---:|---:|---:|---:|---:|---:|---|")
    for r in hist:
        w(f"| {r['feito_em'][:16]} | {r['origem']} | {r['n']} | {r['ate']} | {r['sims']} | {r['semente']} | {_p(r['p_qui'])} | {_p(r['p_auto'])} | {_p(r['p_mc'])} | {NOMES_ESTADO.get(r['classe'], r['classe'])} |")
    w("")
    w("## Gráficos incluídos")
    for im in imagens:
        w(f"- `graficos/{im['nome']}`: {im['titulo']}")
    w("")
    w("## Metodologia (resumo)")
    w("- Motor 01: χ² = (U−1)/U · Σ(Oᵢ−E)²/(n·p·(1−p)), gl = U−1 (correção para sorteio sem reposição); z por número; Bonferroni e Benjamini-Hochberg; IC de Wilson 95%. Federal (modelo v2-centena): χ² de Pearson dos dígitos 0–9 nas posições 3, 4 e 5 dos 5 prêmios (gl 27); o 1º e o 2º algarismos ficam fora porque dependem da emissão.")
    w("- Motor 02: FAC da soma das dezenas (Federal: centena do 1º prêmio, os 3 últimos algarismos), Ljung-Box Q = n(n+2)·Σ r_k²/(n−k); repetição vs. hipergeométrica (K²/U; Federal: posições 3 a 5 iguais ao 1º prêmio anterior, esperado 0,3); metades comparadas por z de Fisher; p do motor = 3 × menor p.")
    w("- Motor 03: séries simuladas sob sorteio honesto com semente registrada; p empírico = (k+1)/(N+1); IC de Wilson do p; p global = 5 × menor p.")
    w("- Estados: decisão por família (frequência; dependência), limite 0,05/2. Investigação registra hipótese e concurso de origem; confirmação só com concursos posteriores.")
    w("")
    w("## Limitações")
    for x in d["limitacoes"]:
        w(f"- {x}")
    w("- Um desvio confirmado descreve o passado; pode deixar de existir (por exemplo, troca de equipamento). Não é recomendação de aposta.")
    return "\n".join(L).replace("= < 0,0001", "< 0,0001")


def base_do_pacote(db, d):
    """Sorteios do periodo analisado (em ordem), ultimo resultado guardado e proximo concurso."""
    L = (db["loterias"].get(d["slug"]) or {})
    res = L.get("resultados") or {}
    sorteios = [{"concurso": int(c), "data": r.get("data"), "dezenas": r["dezenas"], "extra": r.get("extra")}
                for c, r in sorted(res.items(), key=lambda kv: int(kv[0])) if d["de_concurso"] <= int(c) <= d["ate_concurso"]]
    ult = None
    if res:
        c = max(res, key=int); r = res[c]
        ult = {"concurso": int(c), "data": r.get("data"), "dezenas": r["dezenas"], "extra": r.get("extra")}
    return {"sorteios": sorteios, "ultimo": ult, "proximo": L.get("proximo")}


def pacote(rid, imagens, db=None, lock_db=None):
    import base64, html as H, zipfile
    d = detalhe(rid=rid)
    if not d:
        return None, None
    imagens = [im for im in (imagens or []) if isinstance(im, dict) and str(im.get("nome", "")).endswith(".png")][:20]
    base = None
    if db is not None:
        if lock_db:
            with lock_db:
                base = base_do_pacote(db, d)
        else:
            base = base_do_pacote(db, d)
    md = relatorio_md(d, imagens, base)
    eg = estado_geral(d["slug"])   # fora da trava: estado_geral ja usa a trava internamente
    with _lock:
        extra = {"analise": d, "estado_geral": eg,
                 "investigacoes": [x for x in DADOS["investigacoes"] if x["slug"] == d["slug"]],
                 "historico_resumos": [r for r in DADOS["resumos"] if r["slug"] == d["slug"]]}
    if d["slug"] == "federal":
        extra["comparacao_modelo_antigo_x_corrigido"] = comparacao_federal()
    if base:
        extra.update(sorteios=base["sorteios"], ultimo_resultado=base["ultimo"], proximo_concurso=base["proximo"])
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("LEIA_PRIMEIRO_relatorio.md", md)
        z.writestr("analise_completa.json", json.dumps(extra, ensure_ascii=False, indent=1))
        if base:
            sb = io.StringIO(); cw = csv.writer(sb, delimiter=";")
            cw.writerow(["concurso", "data", "dezenas" if d["modo"] == "dezenas" else "bilhetes", "time_ou_mes"])
            for x in base["sorteios"]:
                dz = " ".join(v if isinstance(v, str) else f"{v:02d}" for v in x["dezenas"])
                cw.writerow([x["concurso"], x.get("data") or "", dz, x.get("extra") or ""])
            z.writestr("sorteios.csv", "\ufeff" + sb.getvalue())
        for tipo in ("resumo", "numeros", "historico"):
            nome, txt = csv_de(rid, tipo)
            if nome:
                z.writestr(f"csv/{nome}", txt)
        figs = ""
        for im in imagens:
            nome = "".join(ch for ch in im["nome"] if ch.isalnum() or ch in "._-")
            dados = base64.b64decode(im.get("png", ""))
            z.writestr(f"graficos/{nome}", dados)
            figs += f'<figure><img src="data:image/png;base64,{im.get("png", "")}" alt="{H.escape(im.get("titulo", ""))}"><figcaption>{H.escape(im.get("titulo", ""))}</figcaption></figure>'
        visual = ("<!DOCTYPE html><html lang=pt-BR><meta charset=utf-8><title>Relatório · " + H.escape(d["nome"]) + "</title>"
                  "<style>body{font:15px/1.5 system-ui,Arial;margin:24px auto;max-width:1100px;padding:0 16px;color:#16201b}"
                  "img{width:100%;border-radius:8px}figure{margin:18px 0}figcaption{color:#555;font-size:13px}"
                  "pre{white-space:pre-wrap;background:#f4f6f5;padding:16px;border-radius:8px;font:13px/1.45 Consolas,monospace}"
                  "@media print{figure{break-inside:avoid}}</style>"
                  f"<h1>Inteligência Estatística · {H.escape(d['nome'])}</h1>"
                  f"<p>Concursos {d['de_concurso']}–{d['ate_concurso']} · n = {d['concursos_usados']} · análise de {d['feito_em']}. "
                  "Para PDF: Ctrl+P → Salvar como PDF.</p>" + figs + "<h2>Relatório completo</h2><pre>" + H.escape(md) + "</pre></html>")
        z.writestr("relatorio_visual.html", visual)
    return f"pacote_IA_{d['slug']}_{d['ate_concurso']}.zip", buf.getvalue()


try:
    migrar_federal()
except Exception:
    traceback.print_exc()
