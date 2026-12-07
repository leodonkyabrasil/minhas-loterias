"""Revisa 30: o que aconteceu nos ultimos 30 concursos, sempre ao lado do que o acaso daria.

Descreve o passado. Em sorteios independentes nada aqui muda a chance do proximo concurso; por isso os jogos
montados com dezenas fixadas aqui ficam marcados (modelo "revisa30-v1") e o Pos-sorteio mede o desempenho deles
separadamente, contra o acaso.
"""
import math, random
from collections import Counter

import loterias as M
import estatistica as E

N_PADRAO = 30
MODELO = "revisa30-v1"


def _z(obs, esp, sd):
    return (obs - esp) / sd if sd > 0 else 0.0


def analisar(L, cfg, n=N_PADRAO):
    res = [(c, r) for c, r in M.ordenados(L) if len(r["dezenas"]) == cfg["K"]][-n:]
    if len(res) < 5:
        return None
    U, K, lo, hi = cfg["hi"] - cfg["lo"] + 1, cfg["K"], cfg["lo"], cfg["hi"]
    draws = [[int(x) for x in r["dezenas"]] for _, r in res]
    N = len(draws)
    p = K / U
    universo = range(lo, hi + 1)

    # frequencia: esperado N*K/U por dezena; qui-quadrado ajustado para sorteio sem reposicao
    cnt = Counter(x for d in draws for x in d)
    esp = N * p
    chi = (U - 1) / U * sum((cnt[x] - esp) ** 2 for x in universo) / (N * p * (1 - p))
    p_freq = E.p_chi2(chi, U - 1)
    ordem = sorted(universo, key=lambda x: (-cnt[x], x))
    mais = [{"n": x, "vezes": cnt[x]} for x in ordem[:max(5, K)]]
    menos = [{"n": x, "vezes": cnt[x]} for x in sorted(universo, key=lambda x: (cnt[x], x))[:max(5, K)]]

    # de um concurso para o seguinte: quantas dezenas repetem (esperado K*K/U)
    reps = [len(set(a) & set(b)) for a, b in zip(draws, draws[1:])]
    rep_esp = K * K / U
    rep_sd = math.sqrt((N - 1) * K * p * (1 - p) * (U - K) / (U - 1)) / max(1, N - 1)   # sd da media
    quais = Counter(x for a, b in zip(draws, draws[1:]) for x in set(a) & set(b))

    # padroes: proporcao observada x esperada (hipergeometrica), com sd da media em N sorteios
    def proporcao(nome, conj, explica):
        m = len(conj)
        if m == 0 or m == U:
            return None
        obs = sum(sum(1 for x in d if x in conj) for d in draws) / N
        e = K * m / U
        sd = math.sqrt(K * (m / U) * (1 - m / U) * (U - K) / (U - 1) / N)
        return {"nome": nome, "explica": explica, "obs": round(obs, 3), "esp": round(e, 3), "z": round(_z(obs, e, sd), 2),
                "unidade": "dezenas por sorteio"}

    meio = lo + U // 2
    padroes = [
        proporcao(f"baixas ({lo:02d} a {meio - 1:02d})", set(range(lo, meio)), "dezenas da metade de baixo do volante"),
        proporcao("calendário (até 31)", set(range(max(lo, 1), min(hi, 31) + 1)),
                  "números que podem ser dia do mês (aniversários e datas)"),
        proporcao("pares", {x for x in universo if x % 2 == 0}, "dezenas pares"),
    ]
    media_u = sum(universo) / U
    var_u = sum((x - media_u) ** 2 for x in universo) / U
    soma_obs = sum(sum(d) for d in draws) / N
    soma_sd = math.sqrt(K * var_u * (U - K) / (U - 1) / N)
    padroes.append({"nome": "soma das dezenas", "explica": "soma das dezenas de cada sorteio", "obs": round(soma_obs, 1),
                    "esp": round(K * media_u, 1), "z": round(_z(soma_obs, K * media_u, soma_sd), 2), "unidade": "média"})
    cons = [sum(1 for x in d if x + 1 in d) for d in draws]
    cons_esp = K * (K - 1) / U
    rng = random.Random(f"seq-{U}-{K}")            # desvio da contagem de sequencias: simulacao (sem formula simples)
    amostra = []
    for _ in range(4000):
        s = set(rng.sample(range(U), K))
        amostra.append(sum(1 for x in s if x + 1 in s))
    mu = sum(amostra) / len(amostra)
    cons_sd = math.sqrt(sum((a - mu) ** 2 for a in amostra) / len(amostra) / N)
    padroes.append({"nome": "sequências (ex.: 14-15)", "explica": "pares de dezenas seguidas no mesmo sorteio",
                    "obs": round(sum(cons) / N, 3), "esp": round(cons_esp, 3), "z": round(_z(sum(cons) / N, cons_esp, cons_sd), 2),
                    "unidade": "por sorteio"})
    padroes.append({"nome": "repetidas do concurso anterior", "explica": "dezenas que se repetem de um concurso para o seguinte",
                    "obs": round(sum(reps) / max(1, len(reps)), 3), "esp": round(rep_esp, 3),
                    "z": round(_z(sum(reps) / max(1, len(reps)), rep_esp, rep_sd), 2), "unidade": "por concurso"})
    padroes = [x for x in padroes if x]
    m = len(padroes) + 1                      # + o teste de frequencia
    alfa = 0.05 / m
    for x in padroes:
        x["p"] = E.p_normal(x["z"])   # bilateral
        x["veredito"] = "incomum" if x["p"] < alfa else "dentro do acaso"
    return {"n": N, "de": res[0][0], "ate": res[-1][0], "esperado_por_dezena": round(esp, 2),
            "frequencia": {"p": p_freq, "veredito": "incomum" if p_freq < alfa else "dentro do acaso"},
            "mais": mais, "menos": menos, "repetidas_quais": [{"n": x, "vezes": v} for x, v in quais.most_common(10)],
            "ultimo": {"concurso": res[-1][0], "dezenas": sorted(draws[-1])},
            "padroes": padroes, "alfa": alfa, "testes": m,
            "lacunas": "Números até 31 não saem mais que o acaso nos sorteios, mas são muito mais jogados (datas). "
                       "Fugir deles não aumenta a chance de acertar; diminui a chance de dividir o prêmio se acertar."}
