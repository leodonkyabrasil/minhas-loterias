"""
Estrategia: ferramentas que NAO aumentam a chance de acerto, mas ajudam a decidir quanto e como jogar.

  valor_esperado()  quanto cada R$ 1 apostado devolve em media no proximo concurso, considerando
                    a chance de dividir o premio principal com outros ganhadores.
  popularidade()    indice heuristico de quanto uma combinacao tende a ser escolhida por muita gente
                    (datas, sequencias, desenhos no volante...). Combinacao popular = premio mais dividido.
  fechamento()      desdobramento com garantia matematica verificada: "se m dos sorteados estiverem
                    entre os seus numeros, pelo menos uma aposta tem k acertos".
"""
import itertools, math, random, re, time

try:
    import numpy as np
except Exception:
    np = None

# Precos padrao da aposta minima (editaveis na tela; confira na Caixa)
PRECOS_PADRAO = {"megasena": 6.00, "lotofacil": 3.50, "quina": 3.00, "timemania": 3.50, "diadesorte": 2.50, "lotomania": 3.00}


# ------------------------------------------------------------------ probabilidades
def prob_faixas(cfg, aposta=None):
    """P(j acertos) para uma aposta com 'aposta' numeros (hipergeometrica)."""
    U, K = cfg["hi"] - cfg["lo"] + 1, cfg["K"]
    b = aposta or cfg["aposta"]
    tot = math.comb(U, K)
    return {j: math.comb(b, j) * math.comb(U - b, K - j) / tot for j in range(0, min(b, K) + 1)}


def acertos_da_faixa(nome, cfg):
    """Traduz o nome da faixa do rateio ('15 acertos', 'Quadra', 'Mês de Sorte'...) em acertos ou 'mes'/'time'."""
    t = (nome or "").lower()
    if "mês" in t or "mes " in t or t.startswith("mes"):
        return "mes"
    if "time" in t:
        return "time"
    m = re.search(r"(\d+)\s*acerto", t)
    if m:
        return int(m.group(1))
    if "nenhum" in t or "0 acerto" in t:
        return 0
    for nome_, j in (("sena", 6), ("quina", 5), ("quadra", 4), ("terno", 3), ("duque", 2)):
        if nome_ in t:
            return j
    return None


def premios_medios(resultados, cfg, n=20):
    """Premio medio por faixa (por aposta ganhadora) nos ultimos n concursos com rateio."""
    soma, cont = {}, {}
    for _, r in resultados[-n:]:
        for f in r.get("rateio") or []:
            j = acertos_da_faixa(f.get("faixa"), cfg)
            g, p = f.get("ganhadores"), f.get("premio")
            if j is None or not isinstance(p, (int, float)) or not g:
                continue
            soma[j] = soma.get(j, 0) + p; cont[j] = cont.get(j, 0) + 1
    return {j: soma[j] / cont[j] for j in soma}


def valor_esperado(slug, cfg, resultados, proximo, preco):
    """Valor esperado de UMA aposta simples no proximo concurso."""
    K, b = cfg["K"], cfg["aposta"]
    pf = prob_faixas(cfg)
    medios = premios_medios(resultados, cfg)
    est = (proximo or {}).get("estimativa")
    # quantas apostas devem concorrer: arrecadacao do ultimo concurso / preco (equivalente em apostas simples)
    arrec = next((r.get("valores", {}).get("arrecadado") for _, r in reversed(resultados)
                  if (r.get("valores") or {}).get("arrecadado")), None)
    apostas = arrec / preco if arrec and preco else None
    jack = min(b, K)
    p_j = pf[jack]
    linhas = []
    if est:
        if apostas:
            lam = apostas * p_j                      # outros ganhadores esperados (Poisson)
            fator = (1 - math.exp(-lam)) / lam if lam > 1e-12 else 1.0
            p_dividir = 1 - math.exp(-lam)
        else:
            lam, fator, p_dividir = None, 1.0, None
        linhas.append({"faixa": f"{jack} acertos (principal)", "prob": p_j, "premio": est * fator, "premio_bruto_faixa": est,
                       "valor": p_j * est * fator, "nota": "estimativa da Caixa × fração média que fica com você"})
    else:
        lam, fator, p_dividir = None, None, None
    for j in sorted(pf, reverse=True):
        if j == jack:
            continue
        premiada = j >= cfg["premio_min"] or (cfg.get("premia_zero") and j == 0)
        if premiada and j in medios:
            linhas.append({"faixa": f"{j} acertos", "prob": pf[j], "premio": medios[j], "valor": pf[j] * medios[j],
                           "nota": "média dos últimos 20 concursos"})
    if cfg.get("extra") == "mes" and "mes" in medios:
        linhas.append({"faixa": "Mês da Sorte", "prob": 1 / 12, "premio": medios["mes"], "valor": medios["mes"] / 12, "nota": "prêmio separado"})
    if cfg.get("extra") == "time" and "time" in medios:
        linhas.append({"faixa": "Time do Coração", "prob": 1 / 80, "premio": medios["time"], "valor": medios["time"] / 80, "nota": "prêmio separado"})
    total = sum(l["valor"] for l in linhas)
    return {"slug": slug, "preco": preco, "concurso": (proximo or {}).get("concurso"), "data": (proximo or {}).get("data"),
            "estimativa": est, "apostas_estimadas": apostas, "outros_ganhadores_esperados": lam,
            "chance_dividir_se_ganhar": p_dividir, "fracao_media_do_premio": fator, "faixas": linhas,
            "valor_esperado": total, "retorno_por_real": total / preco if preco else None,
            "empate": (preco - sum(l["valor"] for l in linhas[1:])) / (p_j * fator) if est and fator and p_j else None,
            "avisos": ["Valores da Caixa já descontam o imposto; o prêmio estimado pode mudar até o sorteio.",
                       "A divisão do prêmio supõe escolhas aleatórias dos apostadores; combinações populares dividem mais.",
                       "Retorno abaixo de 1,00 significa que, em média, cada R$ 1 apostado devolve menos que R$ 1."]}


# ------------------------------------------------------------------ popularidade
def popularidade(dezenas, cfg, ultimo=None):
    """Indice 0-100 (heuristico): quanto a combinacao se parece com as que muita gente escolhe.
    A Caixa nao divulga a distribuicao das apostas; os pesos seguem comportamentos bem documentados."""
    d = sorted(dezenas); b = len(d)
    U = cfg["hi"] - cfg["lo"] + 1
    motivos, pts = [], 0.0
    if cfg["hi"] > 31:  # datas de aniversario
        esp = b * sum(1 for x in range(cfg["lo"], cfg["hi"] + 1) if 1 <= x <= 31) / U
        ate31 = sum(1 for x in d if x <= 31)
        if ate31 > esp:
            pts += 30 * (ate31 - esp) / max(b - esp, 1)
            if ate31 == b:
                motivos.append("todos os números são datas (até 31)")
            elif ate31 - esp >= 1.5:
                motivos.append(f"{ate31} de {b} números até 31")
    if cfg["hi"] > 12:
        ate12 = sum(1 for x in d if x <= 12)
        esp12 = b * 12 / U
        if ate12 - esp12 >= 2:
            pts += 6; motivos.append(f"{ate12} números até 12 (meses)")
    pares = sum(1 for a, c in zip(d, d[1:]) if c - a == 1)
    esp_p = b * (b - 1) / U
    if pares > esp_p + 1.5 * math.sqrt(esp_p + 1):
        pts += min(20, 6 * (pares - esp_p)); motivos.append(f"{pares} pares de números seguidos")
    maior = cur = 1
    for a, c in zip(d, d[1:]):
        cur = cur + 1 if c - a == 1 else 1; maior = max(maior, cur)
    if maior >= (6 if b >= 15 else 4):
        pts += 12; motivos.append(f"sequência de {maior} números")
    denso = b / U > 0.3          # Lotofacil (15 de 25) e Lotomania (50 de 100): progressoes surgem em quase todo jogo
    for passo in ([] if denso else range(2, 11)):   # progressoes aritmeticas: 5 10 15 20, 3 6 9 12...
        s = set(d)
        if any(all(x + i * passo in s for i in range(4)) for x in d):
            pts += 12; motivos.append(f"progressão de 4+ números de {passo} em {passo}"); break
    m5 = sum(1 for x in d if x % 5 == 0)
    if not denso and m5 - b / 5 >= 2:
        pts += 6; motivos.append(f"{m5} múltiplos de 5")
    col = 5 if U <= 25 else 10   # desenho no volante
    linhas_, colunas = {}, {}
    for x in d:
        i = x - cfg["lo"]; linhas_[i // col] = linhas_.get(i // col, 0) + 1; colunas[i % col] = colunas.get(i % col, 0) + 1
    if b <= 10 and (max(colunas.values()) >= max(3, b // 2 + 1) or max(linhas_.values()) >= max(3, b // 2 + 1)):
        pts += 10; motivos.append("muitos números na mesma linha ou coluna do volante")
    if ultimo:
        rep = len(set(d) & set(ultimo)); esp_r = b * cfg["K"] / U
        if rep - esp_r >= max(2, 2 * math.sqrt(esp_r)):
            pts += 12; motivos.append(f"repete {rep} números do último sorteio")
    idx = int(round(max(0, min(100, 20 + pts))))
    nivel = "baixa" if idx < 35 else "média" if idx < 60 else "alta"
    return {"indice": idx, "nivel": nivel, "motivos": motivos}


# ------------------------------------------------------------------ fechamentos (desdobramentos)
def _popcount_np(a):
    if hasattr(np, "bitwise_count"):
        return np.bitwise_count(a)
    a = a - ((a >> 1) & 0x5555555555555555)
    a = (a & 0x3333333333333333) + ((a >> 2) & 0x3333333333333333)
    a = (a + (a >> 4)) & 0x0F0F0F0F0F0F0F0F
    return (a * 0x0101010101010101) >> 56


def _bits(x):
    return bin(x).count("1")


def prob_condicao(cfg, v, m):
    """Chance de pelo menos m dos K sorteados estarem entre os v numeros escolhidos."""
    U, K = cfg["hi"] - cfg["lo"] + 1, cfg["K"]
    tot = math.comb(U, K)
    return sum(math.comb(v, j) * math.comb(U - v, K - j) for j in range(m, min(v, K) + 1)) / tot


def fechamento(numeros, cfg, k, m, tempo_max=45, semente=7):
    """Gera apostas (de cfg['aposta'] numeros) tais que: para QUALQUER conjunto de m numeros do grupo,
    alguma aposta contem pelo menos k deles. Greedy com candidatos aleatorios + poda + verificacao completa."""
    pool = sorted(set(int(x) for x in numeros)); v = len(pool); b = cfg["aposta"]; K = cfg["K"]
    if b >= 30:
        raise ValueError("Fechamento não disponível para esta loteria (aposta grande demais).")
    if not (b < v <= 30):
        raise ValueError(f"Escolha de {b + 1} a 30 números para o fechamento.")
    if not (1 <= k <= m <= min(K, v)) or k > b:
        raise ValueError(f"Garantia inválida: use 1 ≤ k ≤ m ≤ {min(K, v)} e k ≤ {b}.")
    if k == m and m <= b and math.comb(v, b) <= 1:
        pass
    n_alvos = math.comb(v, m)
    lim = 120000 if np is not None else 15000
    if n_alvos > lim:
        raise ValueError(f"Combinação grande demais ({n_alvos:,} casos a cobrir). Use menos números ou um m menor.".replace(",", "."))
    t0 = time.time(); rng = random.Random(semente)
    alvos = [sum(1 << i for i in c) for c in itertools.combinations(range(v), m)]
    if np is not None:
        A = np.array(alvos, dtype=np.uint64)
        cobre = lambda c, idx: _popcount_np(A[idx] & np.uint64(c)) >= k
    descob = list(range(len(alvos))) if np is None else np.arange(len(alvos))
    apostas = []
    while len(descob):
        if time.time() - t0 > tempo_max:
            raise ValueError("Não terminou no tempo limite. Use menos números ou uma garantia menor.")
        cands = []
        for _ in range(160):   # candidatos: k numeros de um caso descoberto + o resto aleatorio
            t = alvos[int(descob[rng.randrange(len(descob))])]
            dentro = [i for i in range(v) if t >> i & 1]
            esc = set(rng.sample(dentro, k))
            resto = [i for i in range(v) if i not in esc]
            esc |= set(rng.sample(resto, b - k))
            cands.append(sum(1 << i for i in esc))
        if np is not None:
            sub = descob if len(descob) <= 20000 else descob[np.array(rng.sample(range(len(descob)), 20000))]
            melhor = max(cands, key=lambda c: int(cobre(c, sub).sum()))
            descob = descob[~cobre(melhor, descob)]
        else:
            sub = descob if len(descob) <= 4000 else rng.sample(descob, 4000)
            melhor = max(cands, key=lambda c: sum(1 for i in sub if _bits(alvos[i] & c) >= k))
            descob = [i for i in descob if _bits(alvos[i] & melhor) < k]
        apostas.append(melhor)
    # poda: remove apostas redundantes
    if np is not None:
        M = np.stack([_popcount_np(A & np.uint64(c)) >= k for c in apostas])   # apostas x alvos
        cont = M.sum(0)
        for i in sorted(range(len(apostas)), key=lambda _: rng.random()):
            if (cont[M[i]] >= 2).all():
                cont -= M[i]; M[i] = False; apostas[i] = None
        apostas = [a for a in apostas if a is not None]
        ok = bool((np.stack([_popcount_np(A & np.uint64(c)) >= k for c in apostas]).any(0)).all())
    else:
        ok = all(any(_bits(t & c) >= k for c in apostas) for t in alvos)
    jogos = [[pool[i] for i in range(v) if c >> i & 1] for c in apostas]
    return {"numeros": pool, "k": k, "m": m, "apostas": sorted(jogos), "garantia_verificada": ok,
            "casos_verificados": n_alvos, "segundos": round(time.time() - t0, 1),
            "chance_da_condicao": prob_condicao(cfg, v, m),
            "aposta_multipla_equivalente": math.comb(v, b)}


# ------------------------------------------------------------------ placar (pos-resultado)
def _pz(z):
    return math.erfc(abs(z) / math.sqrt(2))


def _p_poisson(k, lam):
    """p bilateral exato para contagem k com media lam (Poisson)."""
    if lam <= 0:
        return 1.0
    pmf = lambda i: math.exp(-lam + i * math.log(lam) - math.lgamma(i + 1))
    if k >= lam:
        cauda = 1 - sum(pmf(i) for i in range(k))
    else:
        cauda = sum(pmf(i) for i in range(k + 1))
    return min(1.0, 2 * max(cauda, 0.0))


def placar(registros, cfg, preco):
    """registros: [{'n': numeros na aposta, 'acertos': int, 'premiado': bool, 'premio': float|None}]
    Compara acertos e premios observados com o que o acaso daria para apostas do mesmo tamanho."""
    U, K = cfg["hi"] - cfg["lo"] + 1, cfg["K"]
    if not registros:
        return {"n": 0}
    obs = sum(r["acertos"] for r in registros)
    esp = sum(r["n"] * K / U for r in registros)
    var = sum(r["n"] * (K / U) * ((U - K) / U) * ((U - r["n"]) / (U - 1)) for r in registros)
    z = (obs - esp) / math.sqrt(var) if var > 0 else 0.0
    pp = []
    for r in registros:
        pf = prob_faixas(cfg, r["n"])
        pp.append(sum(p for j, p in pf.items() if j >= cfg["premio_min"] or (cfg.get("premia_zero") and j == 0)))
    pr_obs = sum(1 for r in registros if r["premiado"])
    pr_esp = sum(pp)
    p_premios = _p_poisson(pr_obs, pr_esp)   # exato: premios sao raros, a aproximacao normal falha
    gasto = sum(preco * math.comb(r["n"], cfg["aposta"]) for r in registros)
    ganho = sum(r["premio"] or 0 for r in registros if r["premiado"])
    n = len(registros)
    if n < 30:
        concl = f"Poucos dados ({n} apostas conferidas). O teste só começa a dizer algo com dezenas de concursos."
    elif min(_pz(z), p_premios) < 0.01:
        concl = "Acima ou abaixo do acaso de forma significativa. Vale verificar se não há erro nos registros."
    else:
        concl = "Compatível com o acaso: o desempenho é o esperado para jogos escolhidos ao acaso."
    return {"n": n, "acertos_obs": obs, "acertos_esp": esp, "media_obs": obs / n, "media_esp": esp / n,
            "z": z, "p": _pz(z), "premios_obs": pr_obs, "premios_esp": pr_esp, "p_premios": p_premios,
            "gasto": gasto, "ganho": ganho, "conclusao": concl,
            "ganho_obs": "valor só é conhecido para apostas simples"}


# ------------------------------------------------------------------ calibracao da popularidade pelo rateio
FAIXA_CALIBRACAO = {"megasena": 4, "lotofacil": 11, "quina": 2, "timemania": 3, "diadesorte": 4, "lotomania": 15}
NOMES_CARAC = {"datas": "números até 31 (a mais que o normal)", "meses": "números até 12 (a mais que o normal)",
               "seguidos": "pares de números seguidos", "sequencia": "maior sequência", "mult5": "múltiplos de 5",
               "volante": "concentração numa linha/coluna do volante", "repete": "repetições do sorteio anterior",
               "soma": "soma baixa (desvios-padrão abaixo da média)"}


def caracteristicas(dezenas, cfg, anterior=None):
    d = sorted(dezenas); b = len(d); U = cfg["hi"] - cfg["lo"] + 1
    vals = range(cfg["lo"], cfg["hi"] + 1)
    e31 = b * sum(1 for x in vals if 1 <= x <= 31) / U
    e12 = b * sum(1 for x in vals if 1 <= x <= 12) / U
    pares = sum(1 for a, c in zip(d, d[1:]) if c - a == 1)
    maior = cur = 1
    for a, c in zip(d, d[1:]):
        cur = cur + 1 if c - a == 1 else 1; maior = max(maior, cur)
    col = 5 if U <= 25 else 10; lin, co = {}, {}
    for x in d:
        i = x - cfg["lo"]; lin[i // col] = lin.get(i // col, 0) + 1; co[i % col] = co.get(i % col, 0) + 1
    mu = sum(vals) / U; var = sum((v - mu) ** 2 for v in vals) / U
    sd = math.sqrt(b * var * (U - b) / (U - 1)) or 1
    rep = (len(set(d) & set(anterior)) - b * cfg["K"] / U) if anterior else 0.0
    return {"datas": sum(1 for x in d if x <= 31) - e31, "meses": sum(1 for x in d if x <= 12) - e12,
            "seguidos": pares - b * (b - 1) / U, "sequencia": maior, "mult5": sum(1 for x in d if x % 5 == 0) - b / 5,
            "volante": max(lin.values()) + max(co.values()), "repete": rep, "soma": -(sum(d) - b * mu) / sd}


def _ols(X, y):
    """Minimos quadrados com intercepto; devolve coeficientes, erros-padrao e R2 (sem numpy obrigatorio)."""
    n, k = len(X), len(X[0]) + 1
    Z = [[1.0] + list(r) for r in X]
    A = [[sum(Z[t][i] * Z[t][j] for t in range(n)) for j in range(k)] for i in range(k)]
    bvec = [sum(Z[t][i] * y[t] for t in range(n)) for i in range(k)]
    M = [A[i] + [1.0 if i == j else 0.0 for j in range(k)] for i in range(k)]   # inversa por Gauss-Jordan
    for c in range(k):
        piv = max(range(c, k), key=lambda r: abs(M[r][c]))
        if abs(M[piv][c]) < 1e-12:
            return None
        M[c], M[piv] = M[piv], M[c]
        f = M[c][c]; M[c] = [v / f for v in M[c]]
        for r in range(k):
            if r != c and M[r][c]:
                g = M[r][c]; M[r] = [a - g * b_ for a, b_ in zip(M[r], M[c])]
    inv = [row[k:] for row in M]
    beta = [sum(inv[i][j] * bvec[j] for j in range(k)) for i in range(k)]
    res = [y[t] - sum(beta[i] * Z[t][i] for i in range(k)) for t in range(n)]
    s2 = sum(r * r for r in res) / max(n - k, 1)
    ym = sum(y) / n; sst = sum((v - ym) ** 2 for v in y) or 1
    return beta, [math.sqrt(max(s2 * inv[i][i], 0)) for i in range(k)], 1 - sum(r * r for r in res) / sst, math.sqrt(s2)


def calibrar(slug, cfg, resultados, preco, minimo=80):
    """Para cada concurso: y = log(ganhadores reais / ganhadores esperados) numa faixa com muitos ganhadores.
    Se o publico escolhesse ao acaso, y nao dependeria da combinacao sorteada. A regressao de y nas
    caracteristicas da combinacao mostra o que o publico realmente prefere (ou evita)."""
    j = FAIXA_CALIBRACAO.get(slug)
    if j is None:
        return {"pronto": False, "n": 0, "motivo": "Sem faixa de calibração para esta loteria."}
    p = prob_faixas(cfg)[j]
    linhas, ant = [], None
    for c, r in resultados:
        arr = (r.get("valores") or {}).get("arrecadado")
        g = next((f.get("ganhadores") for f in r.get("rateio") or [] if acertos_da_faixa(f.get("faixa"), cfg) == j), None)
        if arr and g and ant is not None and len(r["dezenas"]) == cfg["K"]:
            esp = arr / preco * p
            linhas.append((c, math.log(g / esp), caracteristicas(r["dezenas"], cfg, ant)))
        ant = r["dezenas"]
    n = len(linhas)
    base = {"pronto": False, "n": n, "faixa": j, "minimo": minimo,
            "faltando_dados": sum(1 for _, r in resultados if not (r.get("valores") or {}).get("arrecadado"))}
    if n < minimo:
        base["motivo"] = f"São necessários pelo menos {minimo} concursos com rateio e arrecadação ({n} disponíveis)."
        return base
    nomes = [k for k in NOMES_CARAC if len({round(l[2][k], 6) for l in linhas}) > 1]
    medias = {k: sum(l[2][k] for l in linhas) / n for k in nomes}
    sds = {k: math.sqrt(sum((l[2][k] - medias[k]) ** 2 for l in linhas) / n) or 1 for k in nomes}
    X = [[(l[2][k] - medias[k]) / sds[k] for k in nomes] for l in linhas]   # padronizado: coeficientes comparaveis
    y = [l[1] for l in linhas]
    out = _ols(X, y)
    if not out:
        base["motivo"] = "Dados insuficientes para separar os efeitos."; return base
    beta, se, r2, sres = out
    efeitos = []
    for i, k in enumerate(nomes, 1):
        b_ = beta[i] / sds[k]; e_ = se[i] / sds[k]        # por unidade da caracteristica
        efeitos.append({"id": k, "nome": NOMES_CARAC[k], "coef": b_, "se": e_, "p": _pz(beta[i] / se[i]) if se[i] else 1.0,
                        "efeito_pct": (math.exp(b_) - 1) * 100})
    return dict(base, pronto=True, r2=r2, intercepto=beta[0], residuo=sres, efeitos=efeitos,
                medias=medias, de=linhas[0][0], ate=linhas[-1][0],
                nota="Efeito por unidade: ex. +1 número até 31 além do normal → +X% de ganhadores na faixa de calibração.")


def popularidade_calibrada(modelo, dezenas, cfg, anterior=None):
    """Quantas vezes mais (ou menos) ganhadores que um concurso medio uma combinacao assim teria."""
    if not modelo or not modelo.get("pronto"):
        return None
    x = caracteristicas(dezenas, cfg, anterior)
    lim = 0.05 / max(len(modelo["efeitos"]), 1)   # Bonferroni: so usa efeitos que resistem a correcao
    s = sum(e["coef"] * (x[e["id"]] - modelo["medias"][e["id"]]) for e in modelo["efeitos"] if e["p"] < lim)
    return round(math.exp(s), 2)
