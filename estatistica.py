"""
Inteligencia Estatistica: tres motores independentes para auditar a aleatoriedade dos sorteios.

  Motor 01  Qui-quadrado  - frequencias observadas x esperadas, z por numero, IC de Wilson,
                            correcoes de Bonferroni e Benjamini-Hochberg, condicoes de aplicacao.
  Motor 02  Autocorrelacao - FAC das somas (lags 1..L), Ljung-Box, repeticao entre concursos
                            consecutivos, evolucao da correlacao e comparacao entre metades.
  Motor 03  Monte Carlo   - series simuladas sob a hipotese de sorteio honesto, com semente
                            registrada, p empiricos com IC e distribuicoes de referencia.

Nada aqui preve resultados: os testes so dizem se o historico e compativel com o acaso.
Usa numpy se estiver instalado (muito mais rapido); sem numpy funciona em Python puro.
"""
import hashlib, json, math, random, time

try:
    import numpy as np
except Exception:  # numpy e opcional
    np = None

JANELA_MAX = 1000                      # a analise usa no maximo os 1000 concursos mais recentes
JANELAS = [10, 50, 100, 250, 500, 1000]
ALFA = 0.05


# ------------------------------------------------------------------ funcoes matematicas
def gammq(a, x):
    """Q(a,x) = 1 - P(a,x): gama incompleta regularizada superior (Numerical Recipes)."""
    if x <= 0:
        return 1.0
    gln = math.lgamma(a)
    if x < a + 1:  # serie
        ap, s, d = a, 1.0 / a, 1.0 / a
        for _ in range(1000):
            ap += 1; d *= x / ap; s += d
            if abs(d) < abs(s) * 1e-14:
                break
        return max(0.0, 1.0 - s * math.exp(-x + a * math.log(x) - gln))
    b = x + 1 - a; c = 1e300; d = 1 / b; h = d  # fracao continua
    for i in range(1, 1000):
        an = -i * (i - a); b += 2
        d = an * d + b; d = d if abs(d) > 1e-300 else 1e-300
        c = b + an / c; c = c if abs(c) > 1e-300 else 1e-300
        d = 1 / d; de = d * c; h *= de
        if abs(de - 1) < 1e-14:
            break
    return min(1.0, math.exp(-x + a * math.log(x) - gln) * h)


def p_chi2(stat, df):
    return gammq(df / 2.0, stat / 2.0) if df > 0 else float("nan")


def p_normal(z):
    return math.erfc(abs(z) / math.sqrt(2))


def wilson(k, n, z=1.96):
    if n <= 0:
        return (0.0, 1.0)
    p = k / n; den = 1 + z * z / n
    c = (p + z * z / (2 * n)) / den
    m = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / den
    return (max(0.0, c - m), min(1.0, c + m))


def bh(pvals):
    """Benjamini-Hochberg: devolve os p ajustados (FDR)."""
    m = len(pvals); ordem = sorted(range(m), key=lambda i: pvals[i]); adj = [0.0] * m; ant = 1.0
    for pos in range(m - 1, -1, -1):
        i = ordem[pos]; ant = min(ant, pvals[i] * m / (pos + 1)); adj[i] = min(1.0, ant)
    return adj


def fac(serie, L):
    n = len(serie); m = sum(serie) / n; d = [x - m for x in serie]; den = sum(v * v for v in d) or 1.0
    return [sum(d[t] * d[t + k] for t in range(n - k)) / den for k in range(1, L + 1)]


def ljung_box(r, n):
    return n * (n + 2) * sum(rk * rk / (n - k) for k, rk in enumerate(r, 1))


# ------------------------------------------------------------------ modelos de cada modalidade
class ModeloDezenas:
    """Sorteio de K dezenas distintas entre U (Mega, Lotofacil, Quina, Timemania, Dia de Sorte, Lotomania)."""
    modo = "dezenas"

    def __init__(self, cfg):
        self.lo, self.U, self.K = cfg["lo"], cfg["hi"] - cfg["lo"] + 1, cfg["K"]
        self.p = self.K / self.U
        vals = range(self.lo, self.lo + self.U)
        mu = sum(vals) / self.U; var = sum((v - mu) ** 2 for v in vals) / self.U
        self.media_serie = self.K * mu
        self.var_serie = self.K * var * (self.U - self.K) / (self.U - 1)
        self.rep_mu = self.K * self.K / self.U
        self.rep_var = self.K * self.p * ((self.U - self.K) / self.U) * ((self.U - self.K) / (self.U - 1))
        self.rotulos = [f"{v:02d}" for v in vals]
        self.descricao_serie = "soma das dezenas"

    def tokens(self, sorteio):
        return [x - self.lo for x in sorteio]

    def serie(self, sorteio):
        return sum(sorteio)

    def sd_cat(self, n):
        return math.sqrt(n * self.p * (1 - self.p))

    def esperado(self, n):
        return [n * self.p] * self.U

    def chi(self, cont, n):
        e = n * self.p; v = n * self.p * (1 - self.p)
        # contagens de sorteios sem reposicao: Var menor que a do qui-quadrado classico -> fator (U-1)/U
        return (self.U - 1) / self.U * sum((c - e) ** 2 for c in cont) / v, self.U - 1

    def sobreposicao(self, a, b):
        return len(set(a) & set(b))

    def rho(self, i, j):   # correlacao entre os z de duas categorias diferentes sob H0
        return -1.0 / (self.U - 1)

    def simular(self, rng):
        return rng.sample(range(self.lo, self.lo + self.U), self.K)


class ModeloDigitos:
    """Loteria Federal: 5 premios, cada um um bilhete de 5 algarismos.

    Correcao de modelo (versao "v2"): a Caixa emite uma quantidade VARIAVEL de bilhetes por extracao
    (ex.: 84, 85, 92 ou 96 mil) e numeros acima da emissao sao sorteados de novo. Por isso o 1o algarismo
    (dezena de milhar) e o 2o (milhar) NAO sao uniformes: dependem da emissao, que nao vem nos resultados.
    Os globos 3, 4 e 5 tem sempre bolas de 0 a 9; com emissao multipla de 1.000 o sorteio com nova
    extracao (rejeicao) deixa os 3 ultimos algarismos exatamente uniformes e independentes da emissao.
    Entao so as posicoes 3, 4 e 5 entram nos testes; a serie da autocorrelacao e a centena do 1o premio."""
    modo = "digitos"
    versao = "v2-centena"
    POS = (2, 3, 4)            # indices (0 = 1o algarismo) das posicoes analisadas: 3a, 4a e 5a

    def __init__(self, P=5, premios=5):
        self.P, self.M = P, premios          # P = tamanho do bilhete (validacao); analisadas = POS
        self.np_ = len(self.POS)
        self.U = 10 * self.np_
        base = 10 ** self.np_
        self.media_serie = (base - 1) / 2
        self.var_serie = (base ** 2 - 1) / 12
        self.rep_mu = self.np_ / 10
        self.rep_var = self.np_ * 0.1 * 0.9
        self.rotulos = [f"pos{p + 1}:{d}" for p in self.POS for d in range(10)]
        self.descricao_serie = "centena do 1º prêmio (3 últimos algarismos)"
        self.excluidas = "1º e 2º algarismos (dependem da emissão de bilhetes)"

    def tokens(self, sorteio):
        return [k * 10 + int(b[p]) for b in sorteio for k, p in enumerate(self.POS)]

    def serie(self, sorteio):
        return int("".join(sorteio[0][p] for p in self.POS))

    def sd_cat(self, n):
        return math.sqrt(n * self.M * 0.1 * 0.9)

    def esperado(self, n):
        return [n * self.M * 0.1] * self.U

    def chi(self, cont, n):
        e = n * self.M * 0.1
        return sum((c - e) ** 2 for c in cont) / e, 9 * self.np_

    def sobreposicao(self, a, b):
        return sum(1 for p in self.POS if a[0][p] == b[0][p])

    def rho(self, i, j):
        return -1.0 / 9 if i // 10 == j // 10 else 0.0

    def simular(self, rng):
        return ["".join(str(rng.randrange(10)) for _ in range(self.P)) for _ in range(self.M)]


# ------------------------------------------------------------------ estatisticas de uma serie de sorteios
def resumo(sorteios, mod, L):
    n = len(sorteios)
    cont = [0] * mod.U
    for s in sorteios:
        for t in mod.tokens(s):
            cont[t] += 1
    chi, df = mod.chi(cont, n)
    e, sd = mod.esperado(n)[0], mod.sd_cat(n) or 1
    maxz = max(abs(c - e) / sd for c in cont)
    serie = [mod.serie(s) for s in sorteios]
    r = fac(serie, L)
    rep = sum(mod.sobreposicao(sorteios[i], sorteios[i + 1]) for i in range(n - 1)) / (n - 1)
    return dict(chi=chi, df=df, maxz=maxz, r1=r[0], q=ljung_box(r, n), rep=rep, cont=cont, serie=serie, fac=r)


# ------------------------------------------------------------------ motores
def motor_qui(sorteios, mod, R):
    n = len(sorteios); e = mod.esperado(n)[0]; sd = mod.sd_cat(n) or 1
    p = p_chi2(R["chi"], R["df"])
    zs = [(c - e) / sd for c in R["cont"]]
    pz = [p_normal(z) for z in zs]
    bonf = [min(1.0, x * mod.U) for x in pz]
    fdr = bh(pz)
    ntok = n * (mod.K if mod.modo == "dezenas" else mod.M)
    base = n if mod.modo == "dezenas" else n * mod.M
    ic = [wilson(c, base) for c in R["cont"]]
    cat = [{"rotulo": mod.rotulos[i], "obs": R["cont"][i], "esp": round(e, 3), "z": round(zs[i], 3),
            "p": round(pz[i], 5), "p_bonf": round(bonf[i], 5), "p_fdr": round(fdr[i], 5),
            "ic95": [round(ic[i][0] * base, 2), round(ic[i][1] * base, 2)]} for i in range(mod.U)]
    condicoes = []
    if e < 5:
        condicoes.append(f"Frequência esperada por número = {e:.1f} (abaixo de 5): o p analítico é aproximado; prefira o p do Monte Carlo.")
    if n < 30:
        condicoes.append(f"Amostra pequena ({n} concursos): pouco poder para detectar desvios.")
    anormais = [c["rotulo"] for c in cat if c["p_fdr"] < ALFA]
    return {"estatistica": round(R["chi"], 3), "gl": R["df"], "p": p, "esperado_por_numero": round(e, 3),
            "maior_desvio_z": round(max(zs, key=abs), 3), "numeros_fora_bonferroni": [c["rotulo"] for c in cat if c["p_bonf"] < ALFA],
            "numeros_fora_fdr": anormais, "condicoes": condicoes or ["Condições de aplicação atendidas (esperado ≥ 5)."],
            "categorias": cat, "observacoes_total": ntok}


def motor_auto(sorteios, mod, R, L):
    n = len(sorteios)
    banda = 1.96 / math.sqrt(n)
    p_lb = p_chi2(R["q"], L)
    lags_sig = [k + 1 for k, rk in enumerate(R["fac"]) if p_normal(rk * math.sqrt(n)) * L < ALFA]
    z_rep = (R["rep"] - mod.rep_mu) / math.sqrt(mod.rep_var / (n - 1))
    p_rep = p_normal(z_rep)
    p_r1 = p_normal(R["r1"] * math.sqrt(n))
    # evolucao: r1 em janelas moveis
    w = max(10, min(100, n // 5)); evol = []
    if n >= 2 * w:
        passo = max(1, (n - w) // 40)
        for ini in range(0, n - w + 1, passo):
            evol.append({"fim": ini + w, "r1": round(fac(R["serie"][ini:ini + w], 1)[0], 4)})
    # comparacao entre metades (z de Fisher)
    comp = None
    if n >= 40:
        h = n // 2; a = fac(R["serie"][:h], 1)[0]; b = fac(R["serie"][h:], 1)[0]
        zf = (math.atanh(max(min(a, .999), -.999)) - math.atanh(max(min(b, .999), -.999))) / math.sqrt(1 / (h - 3) + 1 / (n - h - 3))
        comp = {"r1_primeira_metade": round(a, 4), "r1_segunda_metade": round(b, 4), "z": round(zf, 3), "p": p_normal(zf)}
    p_motor = min(1.0, 3 * min(p_lb, p_rep, p_r1))
    return {"r1": round(R["r1"], 4), "banda95": round(banda, 4), "fac": [round(x, 4) for x in R["fac"]], "lags": L,
            "ljung_box": round(R["q"], 3), "p_ljung_box": p_lb, "p_r1": p_r1, "lags_significativos": lags_sig,
            "repeticao_media": round(R["rep"], 4), "repeticao_esperada": round(mod.rep_mu, 4), "z_repeticao": round(z_rep, 3),
            "p_repeticao": p_rep, "evolucao_r1": evol, "janela_evolucao": w, "comparacao_metades": comp,
            "p": p_motor, "nota_p": "p do motor = 3 × menor p entre Ljung-Box, r1 e repetição (Bonferroni)."}


ESTATS = ["chi", "maxz", "r1", "q", "rep"]


def _sim_numpy(mod, n, L, B, gen):
    U, K = mod.U, mod.K
    R = gen.random((B, n, U))
    idx = np.argpartition(R, K, axis=2)[:, :, :K]
    cont = np.bincount((idx + (np.arange(B) * U)[:, None, None]).ravel(), minlength=B * U).reshape(B, U)
    e, v = n * mod.p, n * mod.p * (1 - mod.p)
    chi = (U - 1) / U * ((cont - e) ** 2).sum(1) / v
    maxz = np.abs(cont - e).max(1) / math.sqrt(v)
    soma = idx.sum(2) + mod.lo * K
    d = soma - soma.mean(1, keepdims=True); den = (d * d).sum(1); den[den == 0] = 1
    rs = np.stack([(d[:, :-k] * d[:, k:]).sum(1) / den for k in range(1, L + 1)], 1)
    q = n * (n + 2) * (rs ** 2 / (n - np.arange(1, L + 1))).sum(1)
    ind = np.zeros((B, n, U), dtype=bool)
    np.put_along_axis(ind, idx, True, axis=2)
    rep = (ind[:, 1:, :] & ind[:, :-1, :]).sum(2).mean(1)
    return {"chi": chi, "maxz": maxz, "r1": rs[:, 0], "q": q, "rep": rep, "media": soma.mean(1)}


def _sim_numpy_digitos(mod, n, L, B, gen):
    """Mesmo modelo corrigido: algarismos uniformes e independentes nas posicoes analisadas."""
    P, M = mod.np_, mod.M
    D = gen.integers(0, 10, size=(B, n, M, P), dtype=np.int64)
    tok = D + (np.arange(P) * 10)[None, None, None, :]
    cont = np.bincount((tok.reshape(B, -1) + (np.arange(B) * mod.U)[:, None]).ravel(), minlength=B * mod.U).reshape(B, mod.U)
    e = n * M * 0.1
    chi = ((cont - e) ** 2).sum(1) / e
    maxz = np.abs(cont - e).max(1) / math.sqrt(n * M * 0.09)
    pesos = 10 ** np.arange(P - 1, -1, -1)
    serie = (D[:, :, 0, :] * pesos).sum(2).astype(float)
    d = serie - serie.mean(1, keepdims=True); den = (d * d).sum(1); den[den == 0] = 1
    rs = np.stack([(d[:, :-k] * d[:, k:]).sum(1) / den for k in range(1, L + 1)], 1)
    q = n * (n + 2) * (rs ** 2 / (n - np.arange(1, L + 1))).sum(1)
    rep = (D[:, 1:, 0, :] == D[:, :-1, 0, :]).sum(2).mean(1)
    return {"chi": chi, "maxz": maxz, "r1": rs[:, 0], "q": q, "rep": rep, "media": serie.mean(1)}


def motor_monte_carlo(sorteios, mod, R, L, sims, semente, tempo_max, progresso=None, parar=None):
    n = len(sorteios)
    obs = {k: R[k] for k in ESTATS}
    acum = {k: [] for k in ESTATS + ["media"]}
    feitos, t0 = 0, time.time()
    usa_np = np is not None
    if usa_np:
        gen = np.random.default_rng(semente)
        sim_fn = _sim_numpy if mod.modo == "dezenas" else _sim_numpy_digitos
        B = max(1, min(2000, int(8e6 // (n * mod.U))))
        while feitos < sims:
            b = min(B, sims - feitos)
            out = sim_fn(mod, n, L, b, gen)
            for k in acum:
                acum[k].append(out[k])
            feitos += b
            if progresso: progresso(feitos, sims)
            if (parar and parar()) or time.time() - t0 > tempo_max:
                break
        arr = {k: np.concatenate(v) for k, v in acum.items()}
    else:
        rng = random.Random(semente)
        while feitos < sims:
            sim = [mod.simular(rng) for _ in range(n)]
            s = resumo(sim, mod, L)
            for k in ESTATS:
                acum[k].append(s[k])
            acum["media"].append(sum(s["serie"]) / n)
            feitos += 1
            if feitos % 50 == 0:
                if progresso: progresso(feitos, sims)
                if (parar and parar()) or time.time() - t0 > tempo_max:
                    break
                time.sleep(0)
        arr = acum
    lst = {k: (list(map(float, arr[k])) if usa_np else arr[k]) for k in arr}
    N = len(lst["chi"])
    rep_mu = mod.rep_mu
    cauda = {
        "chi": sum(1 for x in lst["chi"] if x >= obs["chi"]),
        "maxz": sum(1 for x in lst["maxz"] if x >= obs["maxz"]),
        "r1": sum(1 for x in lst["r1"] if abs(x) >= abs(obs["r1"])),
        "q": sum(1 for x in lst["q"] if x >= obs["q"]),
        "rep": sum(1 for x in lst["rep"] if abs(x - rep_mu) >= abs(obs["rep"] - rep_mu)),
    }
    nomes = {"chi": "Qui-quadrado das frequências", "maxz": "Maior desvio de um número (|z| máx.)",
             "r1": "Autocorrelação lag 1 das séries", "q": "Ljung-Box", "rep": "Repetição entre concursos"}
    testes = []
    for k in ESTATS:
        pe = (cauda[k] + 1) / (N + 1)
        lo, hi = wilson(cauda[k], N)
        ordenado = sorted(lst[k]); q = lambda f: ordenado[min(N - 1, int(f * N))]
        testes.append({"id": k, "nome": nomes[k], "observado": round(obs[k], 4), "p": pe, "ic95_p": [round(lo, 5), round(hi, 5)],
                       "referencia": {"p2_5": round(q(.025), 4), "mediana": round(q(.5), 4), "p97_5": round(q(.975), 4)}})
    p_global = min(1.0, len(ESTATS) * min(t["p"] for t in testes))
    hist = {}
    for k in ("chi", "r1", "rep"):
        v = lst[k]; a, b = min(v + [obs[k]]), max(v + [obs[k]])
        if b <= a: b = a + 1
        nb = 40; w = (b - a) / nb; h = [0] * nb
        for x in v:
            h[min(nb - 1, int((x - a) / w))] += 1
        hist[k] = {"inicio": a, "largura": w, "contagens": h, "observado": obs[k]}
    return {"simulacoes_pedidas": sims, "simulacoes_feitas": N, "semente": semente, "segundos": round(time.time() - t0, 1),
            "motor": "numpy" if usa_np else "python", "interrompido_por_tempo": N < sims, "testes": testes,
            "p": p_global, "nota_p": f"p global = {len(ESTATS)} × menor p empírico (Bonferroni).",
            "histogramas": hist, "media_simulada_da_serie": round(sum(lst["media"]) / N, 3)}


ALFA_FAMILIA = ALFA / 2   # duas familias de hipoteses: frequencia e dependencia


def cruzamento(n, m1, m2, m3):
    """Estados da analise atual: normal, observacao ou investigacao.
    Motor 01 e os testes de frequencia do Monte Carlo usam a MESMA informacao (as contagens), assim como
    Motor 02 e os testes de dependencia do Monte Carlo. Por isso a decisao e por familia, nao por motor:
    concordancia dentro de uma familia nao conta como duas descobertas."""
    mc = {t["id"]: t["p"] for t in m3["testes"]}
    p_mc_f = min(1.0, 2 * min(mc["chi"], mc["maxz"]))
    p_mc_d = min(1.0, 3 * min(mc["r1"], mc["q"], mc["rep"]))
    fam = {"frequencia": min(1.0, 2 * min(m1["p"], p_mc_f)), "dependencia": min(1.0, 2 * min(m2["p"], p_mc_d))}
    rejeitam = [k for k, v in fam.items() if v < ALFA_FAMILIA]
    ps = {"Qui-quadrado": m1["p"], "Autocorrelação": m2["p"], "Monte Carlo": m3["p"]}
    fracos = [k for k, v in ps.items() if v < ALFA]
    if n < 30:
        est = "observacao"
        txt = f"Observação: só {n} concursos. Amostra pequena demais para abrir uma investigação."
    elif rejeitam:
        est = "investigacao"
        nomes = {"frequencia": "frequência", "dependencia": "dependência"}
        txt = (f"Investigação: desvio significativo na família de {' e '.join(nomes[r] for r in rejeitam)} após as correções. "
               "Precisa ser examinado e só será confirmado com concursos posteriores (dados independentes).")
    elif fracos:
        est = "observacao"
        txt = f"Observação: pequeno desvio em {', '.join(fracos)} (p < 0,05), sem significância após as correções."
    else:
        est = "normal"
        txt = "Normal: comportamento compatível com o acaso em todas as famílias de testes."
    return {"classe": est, "estado": est, "texto": txt, "familias": fam, "familias_rejeitadas": rejeitam,
            "limite_familia": ALFA_FAMILIA, "p": ps,
            "independencia": "Motor 01 e Monte Carlo compartilham as contagens; Motor 02 e Monte Carlo compartilham a série. "
                             "Concordância entre eles não é confirmação independente.",
            "aviso": "Nenhum estado indica probabilidade de acerto futuro."}


def cruzamento_antigo(n, p1, p2, p3):
    lim = ALFA / 3
    ps = {"Qui-quadrado": p1, "Autocorrelação": p2, "Monte Carlo": p3}
    sig = [k for k, v in ps.items() if v < lim]
    fracos = [k for k, v in ps.items() if v < ALFA]
    if n < 30:
        cls, txt = "insuficiente", f"Evidência estatística insuficiente: só {n} concursos. Com amostras pequenas, os testes têm pouco poder."
    elif len(sig) >= 2:
        cls, txt = "anormalidade", f"Possível anormalidade que requer investigação: {', '.join(sig)} rejeitam o acaso após a correção."
    elif len(sig) == 1:
        cls, txt = "divergencia", f"Divergência entre os testes: só {sig[0]} rejeita o acaso; os demais não confirmam."
    elif fracos:
        cls, txt = "insuficiente", f"Evidência estatística insuficiente: {', '.join(fracos)} com p < 0,05, mas não significativo após a correção para 3 testes."
    else:
        cls, txt = "compativel", "Compatível com a aleatoriedade: nenhum motor rejeita a hipótese de sorteio honesto."
    return {"classe": cls, "texto": txt, "limite_corrigido": lim, "p": ps,
            "aviso": "A concordância entre os motores não indica probabilidade de acerto futuro."}


# ------------------------------------------------------------------ graficos (dados)
def graficos(sorteios, mod, R, qui, base_pvals):
    n = len(sorteios); serie = R["serie"]
    sd = math.sqrt(mod.var_serie)
    w = max(5, min(50, n // 10))
    medias = [{"i": i + 1, "m": round(sum(serie[i + 1 - w:i + 1]) / w, 3)} for i in range(w - 1, n)]
    acum, s = [], 0.0
    for i, x in enumerate(serie, 1):
        s += x; acum.append({"i": i, "m": round(s / i, 3), "lo": round(mod.media_serie - 1.96 * sd / math.sqrt(i), 3),
                             "hi": round(mod.media_serie + 1.96 * sd / math.sqrt(i), 3)})
    blocos = max(1, min(12, n // 5)); tam = n / blocos; mapa = []
    for b in range(blocos):
        parte = sorteios[int(b * tam):int((b + 1) * tam)]; m = len(parte)
        c = [0] * mod.U
        for s_ in parte:
            for t in mod.tokens(s_):
                c[t] += 1
        e = mod.esperado(m)[0]; sdb = mod.sd_cat(m) or 1
        mapa.append([round((x - e) / sdb, 2) for x in c])
    return {"medias_moveis": {"janela": w, "pontos": medias, "teorica": mod.media_serie, "banda": round(1.96 * sd / math.sqrt(w), 3)},
            "convergencia": {"pontos": acum, "teorica": mod.media_serie},
            "mapa_calor": {"blocos": blocos, "concursos_por_bloco": round(tam, 1), "z": mapa, "rotulos": mod.rotulos},
            "tamanhos_amostra": base_pvals, "serie_nome": mod.descricao_serie}


def p_por_tamanho(sorteios, mod):
    out = []
    for j in JANELAS + [len(sorteios)]:
        if j > len(sorteios) or j < 10 or any(o["n"] == j for o in out):
            continue
        sub = sorteios[-j:]; L = max(1, min(20, j // 4))
        R = resumo(sub, mod, L)
        out.append({"n": j, "p_qui": p_chi2(R["chi"], R["df"]), "p_ljung_box": p_chi2(R["q"], L),
                    "p_repeticao": p_normal((R["rep"] - mod.rep_mu) / math.sqrt(mod.rep_var / (j - 1)))})
    return sorted(out, key=lambda o: o["n"])


# ------------------------------------------------------------------ validacao dos dados
def validar(resultados, mod, cfg):
    """resultados: lista [(concurso, sorteio)] ordenada. Devolve (validos, relatorio)."""
    vistos, validos, invalidos, duplicados = set(), [], [], []
    for c, s in resultados:
        if c in vistos:
            duplicados.append(c); continue
        vistos.add(c)
        ok = True
        if mod.modo == "dezenas":
            ok = len(s) == cfg["K"] and len(set(s)) == len(s) and all(cfg["lo"] <= x <= cfg["hi"] for x in s)
        else:
            ok = len(s) >= mod.M and all(len(b) >= mod.P and b[-mod.P:].isdigit() for b in s[:mod.M])
            s = [b[-mod.P:] for b in s[:mod.M]] if ok else s
        (validos if ok else invalidos).append((c, s) if ok else c)
    ausentes = []
    if validos:
        ks = [c for c, _ in validos]
        ausentes = [c for c in range(ks[0], ks[-1] + 1) if c not in vistos]
    return validos, {"validos": len(validos), "invalidos": invalidos[:50], "duplicados": duplicados[:50],
                     "ausentes": len(ausentes), "ausentes_exemplos": ausentes[:30]}


# ------------------------------------------------------------------ assinatura da base
def assinatura(usados, mod=None):
    """Impressao digital dos concursos usados: muda com concurso novo, antigo incluido ou resultado corrigido.
    Na Federal inclui a versao do modelo, para que a correcao do modelo gere uma analise nova."""
    extra = getattr(mod, "versao", "") if mod is not None and mod.modo == "digitos" else ""
    txt = json.dumps(usados, separators=(",", ":")) + extra
    return hashlib.sha1(txt.encode()).hexdigest()[:16]


def assinatura_base(resultados, cfg, janela=None):
    mod = ModeloDigitos() if cfg.get("modo") == "digitos" else ModeloDezenas(cfg)
    validos, _ = validar(resultados, mod, cfg)
    return assinatura(validos[-(janela or JANELA_MAX):], mod), len(validos[-(janela or JANELA_MAX):])


# ------------------------------------------------------------------ confirmacao independente (fora da amostra)
VERIFICACOES = [100, 250, 500, 1000]          # concursos POSTERIORES a origem em que a hipotese e testada
ALFA_VERIFICACAO = ALFA / len(VERIFICACOES)    # alfa dividido entre as verificacoes (evita "testar ate dar")


def hipoteses(mod, m1, m2, m3, cr):
    """Registra, no momento em que a investigacao e aberta, exatamente o que sera testado nos dados novos."""
    fam = cr["familias_rejeitadas"]
    h = {"frequencia": "frequencia" in fam, "acima": [], "abaixo": [], "dependencia": []}
    if h["frequencia"]:
        for i, c in enumerate(m1["categorias"]):
            if c["p_fdr"] < ALFA:
                (h["acima"] if c["z"] > 0 else h["abaixo"]).append(i)
        h["rotulos"] = {i: m1["categorias"][i]["rotulo"] for i in h["acima"] + h["abaixo"]}
    if "dependencia" in fam:
        mc = {t["id"]: t["p"] for t in m3["testes"]}
        sub = {"r1": min(m2["p_r1"], mc["r1"]), "q": min(m2["p_ljung_box"], mc["q"]), "rep": min(m2["p_repeticao"], mc["rep"])}
        h["dependencia"] = [k for k, v in sub.items() if v < ALFA] or ["r1", "q", "rep"]
        h["sinal_r1"] = 1 if m2["r1"] > 0 else -1
        h["sinal_rep"] = 1 if m2["repeticao_media"] > m2["repeticao_esperada"] else -1
    return h


def confirmar(slug, cfg, novos, h):
    """Testa a hipotese registrada usando SO concursos posteriores a origem (sem sobreposicao).
    Testes direcionais quando a direcao foi registrada; p final com Bonferroni pelo numero de testes."""
    mod = ModeloDigitos() if cfg.get("modo") == "digitos" else ModeloDezenas(cfg)
    validos, _ = validar(novos, mod, cfg)
    sorteios = [s for _, s in validos]; n = len(sorteios)
    L = max(1, min(20, n // 4))
    R = resumo(sorteios, mod, L)
    e, sd = mod.esperado(n)[0], mod.sd_cat(n) or 1
    testes = []
    cats = [(i, 1) for i in h.get("acima", [])] + [(i, -1) for i in h.get("abaixo", [])]
    if cats:
        zsum = sum(s * (R["cont"][i] - e) / sd for i, s in cats)
        var = len(cats) + sum(s1 * s2 * mod.rho(i1, i2) for a, (i1, s1) in enumerate(cats)
                                             for b, (i2, s2) in enumerate(cats) if a != b)
        z = zsum / math.sqrt(max(var, 1e-9))
        testes.append({"teste": "Mesmos números, mesma direção", "z": round(z, 3), "p": 0.5 * math.erfc(z / math.sqrt(2))})
    elif h.get("frequencia"):
        testes.append({"teste": "Qui-quadrado nos dados novos", "p": p_chi2(R["chi"], R["df"])})
    for k in h.get("dependencia", []):
        if k == "r1":
            z = h.get("sinal_r1", 1) * R["r1"] * math.sqrt(n)
            testes.append({"teste": "Autocorrelação lag 1 (mesmo sinal)", "z": round(z, 3), "p": 0.5 * math.erfc(z / math.sqrt(2))})
        elif k == "q":
            testes.append({"teste": "Ljung-Box nos dados novos", "p": p_chi2(R["q"], L)})
        elif k == "rep":
            z = h.get("sinal_rep", 1) * (R["rep"] - mod.rep_mu) / math.sqrt(mod.rep_var / (n - 1))
            testes.append({"teste": "Repetição (mesma direção)", "z": round(z, 3), "p": 0.5 * math.erfc(z / math.sqrt(2))})
    if not testes:
        return {"n": n, "testes": [], "p": 1.0}
    p = min(1.0, len(testes) * min(t["p"] for t in testes))
    return {"n": n, "de": validos[0][0], "ate": validos[-1][0], "testes": testes, "p": p}


# ------------------------------------------------------------------ analise completa
def analisar(slug, nome, cfg, resultados, janela=JANELA_MAX, sims=10000, semente=None, tempo_max=600,
             progresso=None, parar=None):
    mod = ModeloDigitos() if cfg.get("modo") == "digitos" else ModeloDezenas(cfg)
    validos, val = validar(resultados, mod, cfg)
    janela = len(validos) if janela == "completo" else min(int(janela or JANELA_MAX), JANELA_MAX)
    usados = validos[-janela:]
    n = len(usados)
    if n < 10:
        return {"erro": f"São necessários pelo menos 10 concursos válidos ({n} disponíveis).", "validacao": val}
    sorteios = [s for _, s in usados]
    L = max(1, min(20, n // 4))
    semente = int(semente) if semente not in (None, "") else random.randrange(1, 2 ** 31)
    R = resumo(sorteios, mod, L)
    m1 = motor_qui(sorteios, mod, R)
    m2 = motor_auto(sorteios, mod, R, L)
    m3 = motor_monte_carlo(sorteios, mod, R, L, int(sims), semente, tempo_max, progresso, parar)
    cr = cruzamento(n, m1, m2, m3)
    modelo = None
    if mod.modo == "digitos":
        modelo = {"versao": mod.versao, "posicoes_analisadas": [p + 1 for p in mod.POS], "excluidas": mod.excluidas,
                  "serie": mod.descricao_serie,
                  "motivo": "A Caixa emite quantidades variáveis de bilhetes por extração (ex.: 84, 85, 92 e 96 mil) e "
                            "sorteia de novo números acima da emissão; por isso o 1º e o 2º algarismos não são uniformes. "
                            "Os globos 3 a 5 têm sempre bolas de 0 a 9 e, com emissão múltipla de 1.000, os 3 últimos "
                            "algarismos são exatamente uniformes."}
    return {"slug": slug, "nome": nome, "modo": mod.modo, "feito_em": time.strftime("%Y-%m-%d %H:%M:%S"),
            "modelo": modelo, "assinatura": assinatura(usados, mod), "hipoteses": hipoteses(mod, m1, m2, m3, cr),
            "janela_pedida": janela, "concursos_usados": n, "de_concurso": usados[0][0], "ate_concurso": usados[-1][0],
            "guardados": len(resultados), "validacao": val, "qui": m1, "auto": m2, "mc": m3, "cruzamento": cr,
            "graficos": graficos(sorteios, mod, R, m1, p_por_tamanho(sorteios, mod)),
            "limitacoes": [
                f"{n:,} concursos reais analisados; {m3['simulacoes_feitas']:,} séries simuladas por computador.".replace(",", "."),
                "Um p pequeno indica um desvio improvável sob o acaso, não um padrão aproveitável para apostas.",
                "Com muitos números e muitos testes, alguns p abaixo de 0,05 aparecem por acaso (por isso as correções).",
                "Mudanças nas regras ou no equipamento de sorteio ao longo do tempo podem afetar comparações longas.",
                "Concursos ausentes na base entram como se o anterior e o seguinte fossem consecutivos nos testes de dependência. Sob o acaso isso não cria alarme falso, mas pode atenuar um pouco uma dependência real; complete a base com \"Completar ausentes\".",
            ] + ([
                "Federal: só os 3 últimos algarismos (posições 3 a 5) entram nos testes. O 1º e o 2º dependem da emissão de "
                "bilhetes de cada extração, que não vem nos resultados baixados.",
                "Federal: a uniformidade dos 3 últimos algarismos é exata quando a emissão é múltipla de 1.000 (caso das "
                "emissões publicadas pela Caixa). Cálculo de poder: mesmo que TODAS as extrações tivessem emissão fora desse "
                "padrão (ex.: 92.100 ou 92.500), o desvio seria de no máximo 1% e o qui-quadrado acusaria em cerca de 5,2% "
                "das vezes, praticamente o mesmo que o acaso (5%). A hipótese das emissões não pode gerar alarme falso.",
                "Federal: o teste tem pouco poder contra desvios pequenos. Com cerca de 1.000 concursos, um dígito 10% mais "
                "frequente em uma posição seria detectado só em cerca de 18% das vezes (15% de desvio: cerca de 44%). "
                "\"Normal\" quer dizer que nenhum desvio foi detectado, não que ele não exista.",
            ] if mod.modo == "digitos" else [])}
