"""Analise pos-sorteio: auditoria dos resultados e avaliacao estatistica dos jogos e das sugestoes.

Principios (iguais aos da Inteligencia Estatistica):
- So conta como desempenho o que foi registrado ANTES do horario do sorteio.
- A referencia e o acaso: acertos de um bilhete de n dezenas seguem a hipergeometrica (K sorteadas de U).
- Bilhetes do mesmo concurso nao sao independentes (dividem o mesmo sorteio): a variancia inclui as covariancias.
- Varios testes ao mesmo tempo: limite corrigido por Bonferroni.
- Nada aqui altera modelos ou sugestoes. Frequencia, atraso ou coincidencia nao viram probabilidade futura.
- Cada concurso oficial gera um relatorio gravado uma unica vez; correcoes posteriores sao acrescentadas, nunca
  sobrescrevem o original.
"""
import hashlib, json, math, os, threading
from datetime import datetime

import loterias as M
import aovivo as V

ARQ = os.path.join(M.PASTA, "dados", "posanalise.json")
MODELO_SUGESTAO = "equilibrada-v1"
JANELA = 500                      # concursos considerados nas estatisticas
_lock = threading.RLock()


ERRO_CARGA = None                 # se o arquivo existe mas nao pode ser lido: modo somente leitura
BLOQUEIO = None                   # se a cadeia de selos esta comprometida: modo somente leitura


def _carregar():
    global ERRO_CARGA
    d = {}
    if os.path.exists(ARQ):
        try:
            with open(ARQ, encoding="utf-8") as f:
                d = json.load(f)
            if not isinstance(d, dict):
                raise ValueError("conteúdo não é um objeto JSON")
            for campo, tipo in (("relatorios", dict), ("correcoes", list), ("versoes", list)):
                if campo in d and not isinstance(d[campo], tipo):
                    raise ValueError(f"estrutura inválida: '{campo}' deveria ser {tipo.__name__}")
            if not all(isinstance(r, dict) and isinstance(r.get("oficial"), dict) for r in d.get("relatorios", {}).values()):
                raise ValueError("estrutura inválida: relatório sem o bloco 'oficial'")
        except Exception as e:
            # NAO comeca do zero: guarda uma copia do arquivo como estava e bloqueia gravacoes
            copia = ARQ.replace(".json", f".ilegivel-{datetime.now():%Y%m%d-%H%M%S}.json")
            try:
                with open(ARQ, "rb") as a, open(copia, "wb") as b:
                    b.write(a.read())
            except Exception:
                copia = None
            ERRO_CARGA = {"erro": str(e)[:200], "copia": copia, "em": M.agora()}
            d = {}
    d.setdefault("relatorios", {}); d.setdefault("correcoes", []); d.setdefault("versoes", [])
    return d


DADOS = _carregar()
DADOS.setdefault("instalado_em", M.agora())
MIN_CONCURSOS = 30                # veredito so com 30 concursos independentes (nao bilhetes)


# ------------------------------------------------------------------ selo de integridade (cadeia SHA-256)
def _hash(rel):
    # v2: protege tudo menos o proprio hash (inclusive data do selo e "selado depois")
    # v1 (relatorios selados na versao 2026-12-06.6): o campo "selo" ficava fora
    fora = ("hash",) if (rel.get("selo") or {}).get("v") == 2 else ("hash", "selo")
    corpo = {k: v for k, v in rel.items() if k not in fora}
    return hashlib.sha256(json.dumps(corpo, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _selar(rel, depois=False):
    rel["hash_anterior"] = DADOS.get("ultimo_hash") or ""
    rel["sequencia"] = DADOS.get("sequencia", 0) + 1
    rel["selo"] = {"v": 2, "em": M.agora(), "selado_depois": depois}
    rel["hash"] = _hash(rel)
    DADOS["ultimo_hash"] = rel["hash"]; DADOS["sequencia"] = rel["sequencia"]


def _cadeia():
    """Relatorios e correcoes formam uma unica cadeia, na ordem em que foram selados."""
    itens = [r for r in DADOS["relatorios"].values() if isinstance(r, dict) and r.get("hash")] + \
            [c for c in DADOS["correcoes"] if isinstance(c, dict) and c.get("hash")]
    return sorted(itens, key=lambda r: r["sequencia"] if isinstance(r.get("sequencia"), int) else -1)


def verificar():
    """Recalcula o selo de cada relatorio e confere a cadeia. Devolve (ok, lista de problemas)."""
    if ERRO_CARGA:
        return False, [f"o arquivo de relatórios não pôde ser lido ({ERRO_CARGA['erro']}); nada foi gravado por cima. "
                       f"Cópia guardada em {ERRO_CARGA['copia'] or '(não foi possível copiar)'}"]
    itens = _cadeia()
    probs, ant = [], ""
    for i, r in enumerate(itens, start=1):
        nome = r.get("id") or f"correção de {r.get('relatorio')}"
        if not isinstance(r.get("sequencia"), int) or not isinstance(r.get("hash"), str):
            probs.append(f"{nome}: campos do selo inválidos"); break
        if r["sequencia"] != i:
            probs.append(f"falta o elo nº {i} da cadeia (registro excluído)"); break
        if _hash(r) != r["hash"]:
            probs.append(f"{nome}: conteúdo alterado depois de gravado")
        if r.get("hash_anterior", "") != ant:
            probs.append(f"{nome}: cadeia quebrada (registro anterior removido ou alterado)")
        ant = r["hash"]
    # o ultimo elo tem de ser o registrado como ultimo: detecta exclusao do(s) ultimo(s) relatorio(s)
    if (DADOS.get("sequencia") or 0) != len(itens):
        probs.append(f"a cadeia deveria ter {DADOS.get('sequencia') or 0} registros e tem {len(itens)} (exclusão no final)")
    elif (DADOS.get("ultimo_hash") or "") != ant:
        probs.append("o último registro não corresponde ao último selo gravado")
    if any(not r.get("hash") for r in DADOS["relatorios"].values()):
        probs.append("há relatório sem selo")
    if any(not c.get("hash") for c in DADOS["correcoes"]):
        probs.append("há correção sem selo (gravada antes da versão 2026-12-06.7)")
    return not probs, probs


# relatorios da versao anterior, ainda sem selo, sao selados agora (marcados como "selado depois")
if not ERRO_CARGA:
    for _r in sorted(DADOS["relatorios"].values(), key=lambda r: r.get("gerado_em") or ""):
        if not _r.get("hash"):
            _selar(_r, depois=True)
    for _c in DADOS["correcoes"]:
        if not _c.get("hash"):
            _selar(_c, depois=True)


BACKUPS = os.path.join(os.path.dirname(ARQ), "posanalise_backup")
ESTADO_BACKUP = {"ok": None, "erro": None, "em": None}


def _salvar():
    if ERRO_CARGA or BLOQUEIO:
        return   # somente leitura: arquivo ilegivel ou cadeia comprometida
    M.gravar_seguro(ARQ, json.dumps(DADOS, ensure_ascii=False))
    # copia de seguranca de cada versao integra (as 20 ultimas), para recuperar se algo for adulterado
    try:
        os.makedirs(BACKUPS, exist_ok=True)
        M.gravar_seguro(os.path.join(BACKUPS, f"posanalise-{DADOS.get('sequencia', 0):06d}.json"), json.dumps(DADOS, ensure_ascii=False))
        for velho in sorted(os.listdir(BACKUPS))[:-20]:
            os.remove(os.path.join(BACKUPS, velho))
        ESTADO_BACKUP.update(ok=True, erro=None, em=M.agora())
    except OSError as e:
        ESTADO_BACKUP.update(ok=False, erro=str(e)[:160], em=M.agora())


def _dt(txt):
    for f in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%dT%H:%M:%S"):
        try:
            return datetime.strptime(txt, f)
        except (TypeError, ValueError):
            pass
    return None


def p_normal2(z):
    return math.erfc(abs(z) / math.sqrt(2))


# ------------------------------------------------------------------ validacao de um resultado oficial
def _nums(dz):
    """Dezenas como inteiros ("01" e 1 viram 1). None se algum valor nao for numero."""
    out = []
    for x in dz or []:
        t = str(x).strip()
        if not t.isdigit():
            return None
        out.append(int(t))
    return out


def validar(slug, conc, r):
    cfg = M.JOGOS[slug]
    bruto = r.get("dezenas") or []
    dz = _nums(bruto)
    checks = [("dezenas numéricas", dz is not None, "" if dz is not None else "valor não numérico")]
    dz = dz or []
    checks.append(("número do concurso", str(conc).isdigit(), str(conc)))
    d = None
    try:
        d = datetime.strptime(r.get("data") or "", "%d/%m/%Y")
    except ValueError:
        pass
    checks.append(("data válida e não futura", bool(d) and d.date() <= datetime.now().date(), r.get("data") or "sem data"))
    checks.append((f"quantidade de dezenas = {cfg['K']}", len(bruto) == cfg["K"], str(len(bruto))))
    checks.append(("sem dezenas repetidas", len(set(dz)) == len(dz), ""))
    checks.append((f"dezenas entre {cfg['lo']} e {cfg['hi']}", bool(dz) and all(cfg["lo"] <= x <= cfg["hi"] for x in dz), ""))
    return [{"teste": t, "ok": bool(ok), "detalhe": det} for t, ok, det in checks]


# ------------------------------------------------------------------ o que conta em cada concurso
def registros(L, slug, conc, r):
    """Bilhetes e sugestao principal que existiam antes do sorteio do concurso, com acertos e expectativa."""
    cfg = M.JOGOS[slug]
    U, K = cfg["hi"] - cfg["lo"] + 1, cfg["K"]
    p = K / U
    try:
        t0 = V.hora_sorteio(slug, r["data"])
    except (KeyError, TypeError, ValueError):
        t0 = None
    sorteadas = set(_nums(r.get("dezenas")) or [])
    out = []

    def item(origem, ident, nome, dezenas, criado):
        n = len(dezenas)
        c = _dt(criado)
        antes = bool(t0 and c and c < t0)
        k = len(set(dezenas) & sorteadas)
        return {"origem": origem, "id": ident, "nome": nome, "dezenas": sorted(dezenas), "criado_em": criado,
                "antes_do_sorteio": antes, "acertos": k, "n": n, "K": K,
                "esperado": round(n * p, 4), "variancia": n * p * (1 - p) * (U - n) / (U - 1)}

    for j in L.get("jogos", []):
        if conc in j["concursos"]:
            origem = "revisa30" if j.get("modelo") == "revisa30-v1" else "meus"
            it = item(origem, j["id"], j.get("nome") or "", j["dezenas"], j.get("criado_em"))
            if j.get("fixas"):
                it["fixas"] = j["fixas"]
                it["acertos_fixas"] = len(set(j["fixas"]) & sorteadas)       # quantas das fixadas sairam
                it["esperado_fixas"] = round(len(j["fixas"]) * p, 4)
            out.append(it)
    # sugestao do app: a versao vigente no horario do sorteio (a ultima criada antes dele)
    sg = [s for s in L.get("sugestoes", []) if s.get("concurso") == conc and s.get("dezenas")]
    antes = [s for s in sg if t0 and _dt(s.get("criado_em")) and _dt(s["criado_em"]) < t0]
    if antes:
        s = max(antes, key=lambda s: _dt(s["criado_em"]))
        it = item("app", f"sug-{conc}", "Sugestão do app", s["dezenas"], s["criado_em"])
        it["modelo"] = s.get("modelo") or "não registrado (sugestão anterior a 06/12/2026)"
        out.append(it)
    elif sg:   # so ha sugestao feita depois do sorteio: registra, mas nao conta
        s = max(sg, key=lambda s: _dt(s.get("criado_em")) or datetime.min)
        it = item("app", f"sug-{conc}", "Sugestão do app", s["dezenas"], s.get("criado_em"))
        it["antes_do_sorteio"] = False
        out.append(it)
    return out, U, p


def _cov(a, b, U, p):
    o = len(set(a) & set(b))
    return p * (1 - p) * (o - (len(a) * len(b) - o) / (U - 1))


# ------------------------------------------------------------------ relatorios gravados (uma vez)
def registrar(db, versao_app):
    """Cria o relatorio de cada concurso oficial ainda sem relatorio (ultimos 30). Nunca sobrescreve."""
    global BLOQUEIO
    novos = []
    with _lock:
        if ERRO_CARGA:
            return novos
        ok, probs = verificar()
        if not ok:
            # cadeia comprometida: nao acrescenta nada (seria selar em cima de dados adulterados)
            BLOQUEIO = {"em": M.agora(), "problemas": probs}
            return novos
        BLOQUEIO = None
        ult = DADOS["versoes"][-1] if DADOS["versoes"] else None
        if not ult or ult["versao_app"] != versao_app or ult["modelo_sugestao"] != MODELO_SUGESTAO:
            DADOS["versoes"].append({"em": M.agora(), "versao_app": versao_app, "modelo_sugestao": MODELO_SUGESTAO})
        for slug, cfg in M.JOGOS.items():
            L = db["loterias"].get(slug)
            if not L:
                continue
            for c, r in M.ordenados(L)[-30:]:
                chave = f"{slug}:{c}"
                regs, U, p = registros(L, slug, c, r)
                existente = DADOS["relatorios"].get(chave)
                if existente:
                    val = validar(slug, c, r)
                    if not all(v["ok"] for v in val):
                        # correcao com resultado invalido: nao e selada; fica pendente
                        DADOS.setdefault("pendentes", {})[chave + ":correcao"] = {
                            "em": M.agora(), "falhas": [v for v in val if not v["ok"]], "dezenas": r.get("dezenas"), "data": r.get("data")}
                        continue
                    (DADOS.get("pendentes") or {}).pop(chave + ":correcao", None)
                    atual = sorted(_nums(r["dezenas"]))
                    ja = [x for x in DADOS["correcoes"] if x["relatorio"] == chave]
                    vigente = ja[-1]["depois"] if ja else existente["oficial"]["dezenas"]
                    if atual != sorted(vigente):   # so registra quando muda em relacao a ultima versao conhecida
                        cor = {"relatorio": chave, "em": M.agora(), "antes": vigente, "depois": atual,
                               "validacao": val, "motivo": "resultado oficial diferente do registrado"}
                        _selar(cor)
                        DADOS["correcoes"].append(cor)
                    continue
                if not regs:
                    continue   # concurso sem bilhete nem sugestao: nada a auditar
                val = validar(slug, c, r)
                if not all(v["ok"] for v in val):
                    # invalido: nao e selado; fica pendente e e reavaliado na proxima atualizacao
                    DADOS.setdefault("pendentes", {})[chave] = {"em": M.agora(), "falhas": [v for v in val if not v["ok"]],
                                                                "dezenas": r.get("dezenas"), "data": r.get("data")}
                    continue
                (DADOS.get("pendentes") or {}).pop(chave, None)
                prov = V.historico(slug, c)
                oficial = sorted(_nums(r["dezenas"]))
                ordem_of = _nums(r["ordem"]) if r.get("ordem") else None
                fontes, diverg = {}, []
                # tipos: igual | ordem_diferente (mesmas dezenas, so a ordem muda: nao e erro) |
                #        conteudo_diferente (divergencia real) | sem_publicacao (atraso: nao tinha o resultado)
                for nome, e in (prov.get("fontes") or {}).items():
                    if nome == "Caixa (oficial)":
                        continue
                    leu = _nums(e.get("dezenas")) if e.get("dezenas") else None
                    if e.get("dezenas") and leu is None:
                        tipo = "conteudo_diferente"   # leitura malformada da fonte
                        leu = [str(x) for x in e["dezenas"]]
                    elif not leu:
                        tipo = "sem_publicacao"
                    elif sorted(leu) != oficial:
                        tipo = "conteudo_diferente"
                    elif e.get("ordem") and ordem_of and _nums(e["ordem"]) != ordem_of:
                        tipo = "ordem_diferente"
                    else:
                        tipo = "igual"
                    fontes[nome] = {"estado": e.get("estado"), "leu": leu, "ordem_publicada": e.get("ordem"), "tipo": tipo}
                    if tipo == "conteudo_diferente":
                        diverg.append({"fonte": nome, "leu": leu})
                if prov.get("provisorio") and sorted(prov["provisorio"]["dezenas"]) != oficial:
                    diverg.append({"fonte": "resultado não oficial (" + " e ".join(prov["provisorio"]["fontes"]) + ")",
                                   "leu": prov["provisorio"]["dezenas"]})
                rel = {"id": chave, "slug": slug, "nome": cfg["nome"], "concurso": c, "data": r.get("data"),
                       "gerado_em": M.agora(), "versao_app": versao_app, "modelo_sugestao_atual": MODELO_SUGESTAO,
                       "oficial": {"dezenas": oficial, "ordem": r.get("ordem"), "extra": r.get("extra"), "fonte": r.get("fonte"),
                                   "visto_em": r.get("detectado_em")},
                       "validacao": val,
                       "provisorio": prov.get("provisorio"), "fontes": fontes,
                       "resumo_fontes": {t: sum(1 for f in fontes.values() if f["tipo"] == t)
                                         for t in ("igual", "ordem_diferente", "conteudo_diferente", "sem_publicacao")},
                       "divergencias": diverg,
                       "registros": [{k: v for k, v in x.items() if k != "variancia"} for x in regs]}
                # retroativo = o resultado ja estava no app antes deste modulo existir (relatorio feito depois)
                rel["retroativo"] = (DADOS.get("instalado_em") or M.agora()) > (r.get("detectado_em") or "").replace("T", " ")[:16]
                _selar(rel)
                DADOS["relatorios"][chave] = rel
                novos.append(chave)
        _salvar()
    return novos


# ------------------------------------------------------------------ estatisticas acumuladas
def analisar(db):
    linhas, series, ultimos = [], {}, []
    testes = 0
    for slug, cfg in M.JOGOS.items():
        L = db["loterias"].get(slug)
        if not L:
            continue
        res = M.ordenados(L)[-JANELA:]
        for origem in ("meus", "app", "revisa30", "fixas"):
            N = obs = esp = var = 0.0
            serie = []
            for c, r in res:
                if not all(v["ok"] for v in validar(slug, c, r)):
                    continue   # resultado que nao passa na validacao nao entra nas estatisticas
                regs, U, p = registros(L, slug, c, r)
                if origem == "fixas":   # so as dezenas fixadas no Revisa 30, como se fossem um bilhete
                    regs = [{**x, "dezenas": x["fixas"], "acertos": x["acertos_fixas"], "esperado": x["esperado_fixas"],
                             "variancia": len(x["fixas"]) * p * (1 - p) * (U - len(x["fixas"])) / (U - 1)}
                            for x in regs if x.get("fixas") and x["antes_do_sorteio"]]
                else:
                    regs = [x for x in regs if x["origem"] == origem and x["antes_do_sorteio"]]
                if not regs:
                    continue
                v = sum(x["variancia"] for x in regs)
                for i in range(len(regs)):
                    for j in range(i + 1, len(regs)):
                        v += 2 * _cov(regs[i]["dezenas"], regs[j]["dezenas"], U, p)
                N += len(regs); obs += sum(x["acertos"] for x in regs); esp += sum(x["esperado"] for x in regs); var += v
                serie.append({"concurso": c, "dif": round(obs - esp, 4), "banda": round(1.96 * math.sqrt(var), 4), "n": int(N)})
            if not N:
                continue
            testes += 1
            z = (obs - esp) / math.sqrt(var) if var > 0 else 0.0
            linhas.append({"slug": slug, "nome": cfg["nome"], "origem": origem, "bilhetes": int(N), "concursos": len(serie),
                           "media_obs": round(obs / N, 4), "media_esp": round(esp / N, 4),
                           "faixa_acaso": [round(max(0.0, (esp - 1.96 * math.sqrt(var)) / N), 4), round((esp + 1.96 * math.sqrt(var)) / N, 4)],
                           "z": round(z, 3), "p": p_normal2(z)})
            series[f"{slug}:{origem}"] = serie
    alfa = 0.05 / max(1, testes)
    for l in linhas:
        if l["concursos"] < MIN_CONCURSOS:
            l["veredito"] = "amostra pequena"
        elif l["p"] < alfa:
            l["veredito"] = "acima do acaso" if l["z"] > 0 else "abaixo do acaso"
        else:
            l["veredito"] = "compatível com o acaso"
    # ultimo concurso de cada modalidade (oficial ou nao oficial do ao vivo)
    hoje_card = {c["slug"]: c for c in V.painel(db)["cards"]}
    for slug, cfg in M.JOGOS.items():
        L = db["loterias"].get(slug)
        if not L:
            continue
        card = hoje_card.get(slug)
        if card and card.get("status") == "provisorio":
            c = card["concurso"]
            r = {"dezenas": card["resultado"]["dezenas"], "data": card["data"]}
            regs, _, _ = registros(L, slug, c, r)
            ultimos.append({"slug": slug, "nome": cfg["nome"], "concurso": c, "status": "provisório",
                            "fontes": card["resultado"]["fontes"], "dezenas": r["dezenas"], "registros": regs})
            continue
        res = M.ordenados(L)
        if not res:
            continue
        c, r = res[-1]
        regs, _, _ = registros(L, slug, c, r)
        st = "oficial"
        if card and card.get("status") in ("aguardando", "sorteando"):
            ultimos.append({"slug": slug, "nome": cfg["nome"], "concurso": card["concurso"], "status": "aguardando resultado",
                            "registros": []})
            continue
        ultimos.append({"slug": slug, "nome": cfg["nome"], "concurso": c, "status": st, "data": r.get("data"),
                        "dezenas": sorted(_nums(r.get("dezenas")) or []), "ordem": r.get("ordem"),
                        "validacao": validar(slug, c, r), "registros": regs})
    for u in ultimos:
        for x in u.get("registros", []):
            x.pop("variancia", None)
    with _lock:
        rels = sorted(DADOS["relatorios"].values(), key=lambda x: (x["data"][6:] + x["data"][3:5] + x["data"][:2]) if x.get("data") else "", reverse=True)
        resumo_rel = [{"id": x["id"], "nome": x["nome"], "concurso": x["concurso"], "data": x["data"], "gerado_em": x["gerado_em"],
                       "retroativo": x.get("retroativo"), "divergencias": len(x["divergencias"]),
                       "resumo_fontes": x.get("resumo_fontes"), "selado_depois": (x.get("selo") or {}).get("selado_depois"),
                       "valido": all(v["ok"] for v in x["validacao"]),
                       "contados": sum(1 for r in x["registros"] if r["antes_do_sorteio"])} for x in rels[:60]]
        integro, problemas = verificar()
        return {"linhas": linhas, "series": series, "alfa": alfa, "testes": testes, "ultimos": ultimos,
                "min_concursos": MIN_CONCURSOS, "integridade": {"ok": integro, "problemas": problemas,
                                                                 "relatorios": len(DADOS["relatorios"]),
                                                                 "registros_na_cadeia": DADOS.get("sequencia") or 0,
                                                                 "ultimo_hash": DADOS.get("ultimo_hash") or "",
                                                                 "somente_leitura": bool(ERRO_CARGA or BLOQUEIO),
                                                                 "backups": BACKUPS, "backup": ESTADO_BACKUP},
                "pendentes": DADOS.get("pendentes") or {},
                "relatorios": resumo_rel, "correcoes": DADOS["correcoes"][-30:], "versoes": DADOS["versoes"][-20:],
                "excluida": "Federal fica fora destas estatísticas: o bilhete não tem dezenas; a conferência dela está na aba Federal."}


def relatorio(rid):
    with _lock:
        return DADOS["relatorios"].get(rid)
