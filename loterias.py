#!/usr/bin/env python3
"""
Loterias Caixa: coleta de resultados, historico em JSON, analise estatistica
(qui-quadrado, autocorrelacao, Monte Carlo), jogos sugeridos e conferencia.

Uso rapido:
    python loterias.py            -> faz tudo pelo terminal (atualizar, conferir, analisar, gerar, agenda)
    python app.py                 -> abre o aplicativo no navegador
    python loterias.py agenda     -> proximos sorteios de todas as modalidades da Caixa
    python loterias.py status megasena
    python loterias.py --ajuda

Nada e apagado: cada resultado novo entra no historico e a analise seguinte
usa todos os concursos guardados (10, depois 11, 12, 13...).
So usa a biblioteca padrao do Python 3.8+ (nao precisa instalar nada).
"""
import argparse, json, math, os, random, shutil, sys, time
from datetime import datetime
from urllib.request import Request, urlopen

PASTA = os.path.dirname(os.path.abspath(__file__))
ARQUIVO = os.path.join(PASTA, "dados", "loterias.json")

FONTES = [  # tentadas em ordem; a primeira e a API publica do portal da Caixa
    ("caixa", "https://servicebus2.caixa.gov.br/portaldeloterias/api/{slug}/{conc}"),
    ("alternativa", "https://loteriascaixa-api.herokuapp.com/api/{slug}/{conc}"),
]

# Modalidades analisadas (numeros). lo/hi = menor e maior dezena do volante.
JOGOS = {
    "megasena":   dict(nome="Mega-Sena",    lo=1, hi=60,  K=6,  aposta=6,  premio_min=4, marc=(6, 20), cor="#209869",
                       faixas={6: "Sena", 5: "Quina", 4: "Quadra"}),
    "lotofacil":  dict(nome="Lotofácil",    lo=1, hi=25,  K=15, aposta=15, premio_min=11, marc=(15, 20), cor="#930089", bloco=5),
    "quina":      dict(nome="Quina",        lo=1, hi=80,  K=5,  aposta=5,  premio_min=2, marc=(5, 15), cor="#260085",
                       faixas={5: "Quina", 4: "Quadra", 3: "Terno", 2: "Duque"}),
    "timemania":  dict(nome="Timemania",    lo=1, hi=80,  K=7,  aposta=10, premio_min=3, marc=(10, 10), cor="#00a650", extra="time"),
    "diadesorte": dict(nome="Dia de Sorte", lo=1, hi=31,  K=7,  aposta=7,  premio_min=4, marc=(7, 15), cor="#cb852b", extra="mes"),
    "lotomania":  dict(nome="Lotomania",    lo=0, hi=99,  K=20, aposta=50, premio_min=15, marc=(50, 50), cor="#f78100", premia_zero=True),
}
# Todas as modalidades da Caixa, para a agenda de sorteios.
TODAS = {"megasena": "Mega-Sena", "lotofacil": "Lotofácil", "quina": "Quina", "lotomania": "Lotomania",
         "timemania": "Timemania", "duplasena": "Dupla Sena", "diadesorte": "Dia de Sorte",
         "supersete": "Super Sete", "maismilionaria": "+Milionária", "federal": "Federal", "loteca": "Loteca"}
FEDERAL = {"nome": "Federal", "modo": "digitos"}   # 5 premios, bilhetes de 5 algarismos
COLETA = list(JOGOS) + ["federal"]                  # modalidades cujos resultados ficam guardados
MESES = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto",
         "setembro", "outubro", "novembro", "dezembro"]

# Ponto de partida: os 10 ultimos concursos ja levantados em 04/12/2026 e os jogos feitos.
SEMENTE = {
    "megasena": {"res": {3085: "10 27 29 37 39 59", 3086: "03 20 35 38 43 46", 3087: "06 10 23 25 48 50",
        3088: "10 21 24 28 34 44", 3089: "17 18 27 36 58 59", 3090: "10 14 27 28 47 57", 3091: "04 19 22 23 28 37",
        3092: "03 29 30 39 44 51", 3093: "09 11 20 32 40 49", 3094: "01 09 17 22 28 53"},
        "aposta": (3095, "10 13 28 33 44 55", None)},
    "lotofacil": {"res": {3837: "03 04 05 07 08 10 11 14 16 17 20 22 23 24 25", 3838: "01 02 05 07 08 10 11 12 13 15 16 17 20 23 25",
        3839: "01 03 04 05 07 08 09 10 12 14 15 18 19 21 24", 3840: "01 02 05 06 07 08 09 12 13 14 15 17 18 23 25",
        3841: "03 04 05 08 10 12 13 14 16 17 18 21 22 23 25", 3842: "03 04 06 08 09 10 12 13 14 15 18 20 21 23 24",
        3843: "02 03 04 05 06 07 08 09 10 11 13 16 21 24 25", 3844: "03 04 05 06 07 09 10 12 13 15 18 21 22 23 24",
        3845: "02 03 04 05 06 07 08 11 13 14 17 20 21 23 25", 3846: "01 02 06 08 10 11 12 15 16 17 20 21 22 23 24"},
        "aposta": (3847, "02 04 05 07 08 10 11 12 13 16 19 20 21 23 25", None)},
    "quina": {"res": {7169: "35 41 44 59 80", 7170: "03 07 11 19 53", 7171: "13 16 25 28 57", 7172: "04 11 40 45 48",
        7173: "01 20 48 54 63", 7174: "02 31 33 35 76", 7175: "28 36 54 59 69", 7176: "05 14 30 37 61",
        7177: "34 49 50 59 71", 7178: "20 23 26 48 79"},
        "aposta": (7179, "09 22 48 59 66", None)},
    "timemania": {"res": {2467: "02 11 12 23 31 65 67", 2468: "03 15 22 31 38 47 61", 2469: "04 14 15 16 33 38 57",
        2470: "03 04 06 22 51 71 79", 2471: "18 19 32 34 43 67 70", 2472: "19 44 46 55 65 67 79",
        2473: "07 11 16 20 23 41 42", 2474: "07 17 18 20 27 50 75", 2475: "09 13 21 23 59 61 68",
        2476: "06 25 29 34 53 59 69"},
        "aposta": (2477, "07 19 23 36 48 52 59 67 74 80", "seu time")},
    "diadesorte": {"res": {1355: "02 03 08 13 22 27 28|janeiro", 1356: "02 07 14 19 22 25 28|fevereiro",
        1357: "05 06 08 17 20 26 28|maio", 1358: "01 08 12 14 19 21 31|maio", 1359: "01 04 06 09 19 25 27|junho",
        1360: "02 11 15 24 26 27 30|outubro", 1361: "04 11 16 18 23 27 28|outubro", 1362: "04 07 11 12 23 24 29|fevereiro",
        1363: "03 08 19 20 21 26 29|novembro", 1364: "02 04 05 09 13 26 30|dezembro"},
        "aposta": (1365, "03 08 10 13 19 26 28", "setembro")},
}


# ---------------------------------------------------------------- armazenamento
def carregar():
    if os.path.exists(ARQUIVO):
        with open(ARQUIVO, encoding="utf-8") as f:
            db = json.load(f)
        for L in db["loterias"].values():  # arquivos da versao 1: "apostas" vira "sugestoes"
            if "apostas" in L:
                L.setdefault("sugestoes", []).extend(L.pop("apostas"))
            L.setdefault("sugestoes", []); L.setdefault("jogos", []); L.setdefault("analises", [])
        return db
    db = {"versao": 2, "criado_em": agora(), "loterias": {}}
    for slug, s in SEMENTE.items():
        L = lot(db, slug)
        for c, txt in s["res"].items():
            dz, _, ex = txt.partition("|")
            L["resultados"][str(c)] = {"dezenas": [int(x) for x in dz.split()], "extra": ex or None,
                                       "data": None, "fonte": "semente"}
        c, dz, ex = s["aposta"]
        dz = [int(x) for x in dz.split()]
        L["sugestoes"].append({"concurso": c, "dezenas": dz, "extra": ex, "criado_em": agora(),
                               "base_n": 10, "origem": "conversa 04/12/2026"})
        novo_jogo(db, slug, dz, c, 1, None if ex == "seu time" else ex, "Jogo da conversa 04/12")
    return db


def novo_jogo(db, slug, dezenas, concurso, qtd=1, extra=None, nome=""):
    """Cadastra um jogo do usuario. qtd > 1 = mesmo jogo por varios concursos seguidos (teimosinha)."""
    cfg = JOGOS[slug]
    dz = sorted({int(x) for x in dezenas})
    a, b = cfg["marc"]
    if not (a <= len(dz) <= b) or any(not (cfg["lo"] <= x <= cfg["hi"]) for x in dz):
        raise ValueError(f"{cfg['nome']}: marque de {a} a {b} números entre {cfg['lo']:02d} e {cfg['hi']:02d}")
    qtd = max(1, min(int(qtd or 1), 24))
    j = {"id": f"{slug}-{int(time.time() * 1000)}-{random.randint(100, 999)}", "nome": (nome or "").strip()[:60],
         "dezenas": dz, "extra": (extra or None), "concursos": [int(concurso) + i for i in range(qtd)],
         "criado_em": agora(), "conferencias": {}}
    lot(db, slug)["jogos"].append(j)
    return j


def avaliar(cfg, dezenas, extra, r):
    ac = len(set(dezenas) & set(r["dezenas"]))
    premiado = ac >= cfg["premio_min"] or bool(cfg.get("premia_zero") and ac == 0)
    extra_ok = None
    if cfg.get("extra") and extra and r.get("extra"):
        a, b = extra.strip().lower(), r["extra"].strip().lower()
        extra_ok = a == b if cfg["extra"] == "mes" else (a in b or b.split("/")[0] in a)
    valor = None
    if premiado and len(dezenas) == cfg["aposta"]:
        for f in (r.get("rateio") or []):
            nomef = (f.get("faixa") or "").lower().strip()
            if f"{ac} acerto" in nomef or cfg.get("faixas", {}).get(ac, "#").lower() == nomef:
                valor = f.get("premio"); break
    return {"acertos": ac, "acertadas": sorted(set(dezenas) & set(r["dezenas"])), "premiado": premiado,
            "extra_ok": extra_ok, "premio_por_aposta": valor, "em": agora()}


_GRAVANDO = __import__("threading").Lock()   # uma gravacao por vez dentro do app


def gravar_seguro(caminho, conteudo, backup=False, tentativas=25):
    """Grava num temporario exclusivo e troca pelo arquivo final. No Windows, se o arquivo estiver
    momentaneamente preso (antivirus, indexador, outra tarefa), espera e tenta de novo."""
    import threading
    os.makedirs(os.path.dirname(caminho), exist_ok=True)
    with _GRAVANDO:
        tmp = f"{caminho}.{os.getpid()}.{threading.get_ident()}.tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(conteudo)
        espera = 0.1
        for i in range(tentativas):
            try:
                if backup and os.path.exists(caminho):
                    shutil.copy2(caminho, caminho + ".bak")
                os.replace(tmp, caminho)
                return
            except PermissionError:
                if i == tentativas - 1:
                    try:
                        os.remove(tmp)
                    except OSError:
                        pass
                    raise
                time.sleep(espera)
                espera = min(espera * 1.5, 1.0)


def salvar(db):
    gravar_seguro(ARQUIVO, json.dumps(db, ensure_ascii=False, indent=1), backup=True)


def lot(db, slug):
    return db["loterias"].setdefault(slug, {"resultados": {}, "sugestoes": [], "jogos": [], "analises": [], "proximo": None})


def agora():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def ordenados(L):
    return [(int(c), r) for c, r in sorted(L["resultados"].items(), key=lambda kv: int(kv[0]))]


# ---------------------------------------------------------------- coleta
def baixar(slug, conc=None):
    """Busca um concurso (ou o ultimo, se conc=None). Devolve dict normalizado ou None."""
    for nome, url in FONTES:
        alvo = url.format(slug=slug, conc=(conc if conc else ("" if nome == "caixa" else "latest"))).rstrip("/")
        try:
            req = Request(alvo, headers={"User-Agent": "Mozilla/5.0 (loterias.py)", "Accept": "application/json"})
            with urlopen(req, timeout=20) as r:
                j = json.loads(r.read().decode("utf-8"))
            n = normalizar(j)
            if n and n["concurso"]:
                n["fonte"] = nome
                return n
        except Exception as e:  # tenta a proxima fonte
            ultimo_erro[slug] = f"{nome}: {e}"
    return None


ultimo_erro = {}


def normalizar(j):
    if not isinstance(j, dict):
        return None
    if "numero" in j:  # formato da API da Caixa
        rat = [{"faixa": r.get("descricaoFaixa"), "ganhadores": r.get("numeroDeGanhadores"),
                "premio": r.get("valorPremio")} for r in (j.get("listaRateioPremio") or [])]
        return dict(concurso=j.get("numero"), data=j.get("dataApuracao"),
                    dezenas=j.get("listaDezenas") or j.get("dezenasSorteadasOrdemSorteio") or [],
                    ordem=j.get("dezenasSorteadasOrdemSorteio") or None,
                    extra="".join(ch for ch in (j.get("nomeTimeCoracaoMesSorte") or "") if ch.isprintable()).strip() or None, rateio=rat,
                    acumulou=j.get("acumulado"), prox_concurso=j.get("numeroConcursoProximo"),
                    prox_data=j.get("dataProximoConcurso"), prox_estimativa=j.get("valorEstimadoProximoConcurso"),
                    valores=valores_financeiros(j))
    if "concurso" in j:  # formato da API alternativa
        rat = [{"faixa": r.get("descricao"), "ganhadores": r.get("ganhadores"), "premio": r.get("valorPremio")}
               for r in (j.get("premiacoes") or [])]
        return dict(concurso=j.get("concurso"), data=j.get("data"), dezenas=j.get("dezenas") or [],
                    ordem=j.get("dezenasOrdemSorteio") or None,
                    extra=(j.get("timeCoracao") or j.get("mesSorte") or "").strip() or None, rateio=rat,
                    acumulou=j.get("acumulou"), prox_concurso=j.get("proximoConcurso"),
                    prox_data=j.get("dataProximoConcurso"), prox_estimativa=j.get("valorEstimadoProximoConcurso"),
                    valores=valores_financeiros(j))
    return None


def valores_financeiros(j):
    """Arrecadacao e acumulados informados pela Caixa (mesmos nomes nas duas fontes)."""
    def num(k):
        v = j.get(k)
        try:
            return float(v) if v not in (None, "") else None
        except (TypeError, ValueError):
            return None
    return {"arrecadado": num("valorArrecadado"), "acumulado_proximo": num("valorAcumuladoProximoConcurso"),
            "estimativa_proximo": num("valorEstimadoProximoConcurso"),
            "acumulado_especial": num("valorAcumuladoConcursoEspecial"),
            "acumulado_final_0_5": num("valorAcumuladoConcurso_0_5")}


def guardar_resultado(L, n, slug=None):
    chave = str(int(n["concurso"]))
    antes = L["resultados"].get(chave) or {}
    detectado = antes.get("detectado_em") or datetime.now().isoformat(timespec="seconds")   # quando o app viu pela 1a vez
    dz = []
    for x in n["dezenas"]:
        if slug == "federal":  # bilhetes: guarda como texto para nao perder zeros a esquerda
            t = "".join(ch for ch in str(x) if ch.isdigit())
            if len(t) >= 5:
                dz.append(t)
            continue
        try:
            dz.append(int(x))
        except (TypeError, ValueError):
            pass
    if slug == "federal":
        L["resultados"][chave] = {"dezenas": dz, "extra": None, "data": n.get("data"),
                                  "rateio": n.get("rateio"), "fonte": n.get("fonte"),
                                  "valores": n.get("valores"), "detectado_em": detectado}
        return
    ordem = []
    for x in (n.get("ordem") or []):   # ordem real em que as bolas sairam (quando a fonte informa)
        try:
            ordem.append(int(x))
        except (TypeError, ValueError):
            pass
    if sorted(ordem) != sorted(dz):
        ordem = antes.get("ordem") if antes.get("ordem") and sorted(antes["ordem"]) == sorted(dz) else None
    L["resultados"][chave] = {"dezenas": sorted(dz), "extra": n.get("extra"), "data": n.get("data"),
                              "rateio": n.get("rateio"), "acumulou": n.get("acumulou"),
                              "fonte": n.get("fonte"), "valores": n.get("valores"),
                              "ordem": ordem, "detectado_em": detectado}


def atualizar(db, slugs, inicial=10, pausa=0.4):
    for slug in TODAS:
        if slug not in slugs and slug in JOGOS:
            continue  # (a Federal e as demais entram sempre: agenda; a Federal tambem guarda resultados)
        L = lot(db, slug)
        ult = baixar(slug)
        # o endereco de "ultimo resultado" da Caixa pode ficar preso em cache: se o proximo concurso ja devia
        # ter sido sorteado, busca ele pelo numero
        prev = L.get("proximo") or {}
        try:
            ja_passou = bool(prev.get("data")) and datetime.strptime(prev["data"], "%d/%m/%Y").date() <= datetime.now().date()
        except ValueError:
            ja_passou = False
        if ult and ja_passou and prev.get("concurso") and int(prev["concurso"]) > int(ult["concurso"]) \
                and str(prev["concurso"]) not in L["resultados"]:
            r2 = baixar(slug, int(prev["concurso"]))
            if r2 and r2.get("dezenas") and int(r2["concurso"]) == int(prev["concurso"]):
                ult = r2
        if not ult:
            log(f"  {TODAS[slug]:<13} sem conexão ({ultimo_erro.get(slug, '?')})")
            continue
        L["proximo"] = {"concurso": ult.get("prox_concurso"), "data": ult.get("prox_data"),
                        "estimativa": ult.get("prox_estimativa"), "visto_em": agora()}
        if slug not in COLETA:
            continue  # demais modalidades: so agenda
        novos = 0
        conhecidos = {int(c) for c in L["resultados"]}
        topo = int(ult["concurso"])
        if str(topo) not in L["resultados"]:
            guardar_resultado(L, ult, slug); novos += 1
        inicio = (max(conhecidos) + 1) if conhecidos else topo - inicial + 1
        for c in range(inicio, topo):  # preenche os concursos que faltam, nunca apaga
            if str(c) in L["resultados"]:
                continue
            time.sleep(pausa)
            r = baixar(slug, c)
            if r:
                guardar_resultado(L, r, slug); novos += 1
        # completa data e premios dos concursos que vieram so com os numeros (semente da conversa)
        completos = 0
        for c in sorted((c for c, r in L["resultados"].items() if r.get("fonte") == "semente"), key=int)[:15]:
            time.sleep(pausa)
            r = baixar(slug, int(c))
            if r and r.get("dezenas"):
                guardar_resultado(L, r, slug); completos += 1
        recentes = sorted(L["resultados"], key=int)[-30:]
        for c in [c for c in recentes if "valores" not in L["resultados"][c] and L["resultados"][c].get("fonte") != "semente"][:15]:
            time.sleep(pausa)
            r = baixar(slug, int(c))
            if r and r.get("valores"):
                L["resultados"][c]["valores"] = r["valores"]
                if r.get("acumulou") is not None:
                    L["resultados"][c]["acumulou"] = r["acumulou"]
                completos += 1
        log(f"  {TODAS[slug]:<13} último {topo} · {novos} novo(s)" + (f" · {completos} completado(s)" if completos else "")
            + f" · histórico {len(L['resultados'])}")


def baixar_historico(L, slug, alvo=1000, pausa=0.35, progresso=None, parar=None, ao_salvar=None, falhas=None, lista=None):
    """Baixa concursos anteriores ate o historico ter 'alvo' concursos seguidos (terminando no ultimo).
    Tambem preenche buracos no meio. Concursos que falham ganham uma segunda tentativa no fim;
    os que continuam faltando vao para a lista 'falhas' (concurso, motivo). Nunca apaga nada."""
    if not L["resultados"]:
        return 0
    topo = max(int(c) for c in L["resultados"])
    faltam = [c for c in range(topo, max(0, topo - alvo), -1) if str(c) not in L["resultados"]]
    if lista is not None:   # so os concursos pedidos (ex.: buracos no meio da base)
        faltam = [c for c in lista if str(c) not in L["resultados"]]
    feitos, erros, tentados = 0, [], 0
    total = len(faltam)
    for rodada, lista in enumerate([faltam, None]):
        if rodada == 1:
            lista = [c for c, _ in erros]; erros = []
            if not lista:
                break
            total += len(lista)
        for c in lista:
            if parar and parar():
                break
            ultimo_erro.pop(slug, None)
            r = baixar(slug, c)
            if r and r.get("dezenas"):
                if ao_salvar:
                    ao_salvar(r)   # quem chama grava no banco atual (o app pode ter recarregado os dados)
                else:
                    guardar_resultado(L, r, slug)
                feitos += 1
            else:
                erros.append((c, ultimo_erro.get(slug) or ("resposta sem números sorteados" if r else "sem resposta")))
            tentados += 1
            if progresso:
                progresso(tentados, total)
            time.sleep(pausa * (3 if rodada else 1))
    if falhas is not None:
        falhas.extend(erros)
    return feitos


# ---------------------------------------------------------------- estatistica
def estatisticas(draws, cfg):
    U = cfg["hi"] - cfg["lo"] + 1
    K, n = cfg["K"], len(draws)
    e = n * K / U
    cnt = [0] * U
    for d in draws:
        for x in d:
            if cfg["lo"] <= x <= cfg["hi"]:
                cnt[x - cfg["lo"]] += 1
    chi = sum((c - e) ** 2 / e for c in cnt)
    reps = [len(set(draws[i]) & set(draws[i + 1])) for i in range(n - 1)]
    rep = sum(reps) / len(reps) if reps else 0
    s = [sum(d) for d in draws]
    m = sum(s) / n
    den = sum((x - m) ** 2 for x in s) or 1
    r1 = sum((s[i] - m) * (s[i + 1] - m) for i in range(n - 1)) / den
    return chi, rep, r1, cnt


def analisar_lot(L, cfg, sims=None, seed=1):
    res = ordenados(L)[-JANELA:]
    draws = [r["dezenas"] for _, r in res if len(r["dezenas"]) == cfg["K"]]
    n = len(draws)
    if n < 5:
        return None
    U = cfg["hi"] - cfg["lo"] + 1
    chi, rep, r1, cnt = estatisticas(draws, cfg)
    rep_esp = cfg["K"] * cfg["K"] / U
    sims = sims or max(1500, min(10000, 3_000_000 // (n * cfg["K"])))
    rng = random.Random(seed)
    pool = range(cfg["lo"], cfg["hi"] + 1)
    c_chi = c_rep = c_r1 = 0
    for _ in range(sims):
        sim = [rng.sample(pool, cfg["K"]) for _ in range(n)]
        a, b, c, _ = estatisticas(sim, cfg)
        c_chi += a >= chi
        c_rep += abs(b - rep_esp) >= abs(rep - rep_esp)
        c_r1 += abs(c) >= abs(r1)
    p = dict(chi=c_chi / sims, rep=c_rep / sims, r1=c_r1 / sims)
    lo = cfg["lo"]
    ordem = sorted(range(U), key=lambda i: (-cnt[i], i))
    return {"n": n, "ate_concurso": res[-1][0], "feito_em": agora(), "simulacoes": sims,
            "qui_quadrado": {"estatistica": round(chi, 2), "p_monte_carlo": round(p["chi"], 3)},
            "repeticao": {"media": round(rep, 3), "esperado": round(rep_esp, 3), "p_monte_carlo": round(p["rep"], 3)},
            "autocorrelacao_somas": {"r1": round(r1, 3), "p_monte_carlo": round(p["r1"], 3)},
            "mais_frequentes": [[i + lo, cnt[i]] for i in ordem[:8]],
            "ausentes": [i + lo for i in range(U) if cnt[i] == 0][:30],
            "conclusao": ("ATENÇÃO: desvio forte (p<0,01) — vale observar nas próximas rodadas"
                          if min(p.values()) < 0.01 else "compatível com sorteio aleatório")}


# ---------------------------------------------------------------- gerador
def hipergeo_sd(n, sucesso, U):
    return math.sqrt(max(n * (sucesso / U) * (1 - sucesso / U) * (U - n) / max(U - 1, 1), 1e-9))


JANELA = 1000   # mesma janela rolante da Inteligencia Estatistica


def assinatura_res(res):
    """Impressao digital da base (concursos + dezenas): muda com qualquer inclusao ou correcao."""
    import hashlib
    return hashlib.sha1(json.dumps([[c, r["dezenas"]] for c, r in res], separators=(",", ":")).encode()).hexdigest()[:16]


def gerar_lot(L, cfg, conc, seed_extra="", intel=None, fixas=None):
    """Sugestao sempre equilibrada. A Inteligencia Estatistica e so informada: um desvio historico,
    mesmo confirmado, descreve o passado e nao vira recomendacao de aposta."""
    res = ordenados(L)[-JANELA:]
    draws = [r["dezenas"] for _, r in res if len(r["dezenas"]) == cfg["K"]]
    if not draws:
        return None
    U, A, lo = cfg["hi"] - cfg["lo"] + 1, cfg["aposta"], cfg["lo"]
    _, _, _, cnt = estatisticas(draws, cfg)
    ultimo = set(draws[-1])
    media_u = sum(range(cfg["lo"], cfg["hi"] + 1)) / U
    var_u = sum((x - media_u) ** 2 for x in range(cfg["lo"], cfg["hi"] + 1)) / U
    soma_e, soma_sd = A * media_u, math.sqrt(A * var_u * (U - A) / (U - 1))
    impares = sum(1 for x in range(cfg["lo"], cfg["hi"] + 1) if x % 2)
    imp_e, imp_sd = A * impares / U, hipergeo_sd(A, impares, U)
    rep_e, rep_sd = A * cfg["K"] / U, hipergeo_sd(A, cfg["K"], U)
    bloco = cfg.get("bloco", 10)
    nb = math.ceil(U / bloco)
    quentes = set(sorted(range(cfg["lo"], cfg["hi"] + 1), key=lambda x: (-cnt[x - lo], x))[:max(1, U // 5)])
    q_e = A * len(quentes) / U
    rng = random.Random(f"{cfg['nome']}-{conc}-{len(draws)}{seed_extra}")
    fixas = sorted(set(int(x) for x in (fixas or []) if cfg["lo"] <= int(x) <= cfg["hi"]))[:A - 1]
    pool = [x for x in range(cfg["lo"], cfg["hi"] + 1) if x not in fixas]
    melhor, melhor_s = None, 1e18
    for _ in range(30000):
        c = sorted(fixas + rng.sample(pool, A - len(fixas)))   # as fixadas ficam; o motor escolhe o resto
        s = ((sum(c) - soma_e) / soma_sd) ** 2
        s += ((sum(x % 2 for x in c) - imp_e) / imp_sd) ** 2
        s += ((len(ultimo.intersection(c)) - rep_e) / rep_sd) ** 2
        blocos = [0] * nb
        for x in c:
            blocos[(x - lo) // bloco] += 1
        eb = A / nb
        s += sum((b - eb) ** 2 for b in blocos) / max(eb, 0.5) / nb * 2
        s += 0.5 * ((sum(1 for x in c if x in quentes) - q_e) / max(math.sqrt(q_e), 0.5)) ** 2
        if s < melhor_s:
            melhor, melhor_s = c, s
    extra = None
    if cfg.get("extra") == "mes":
        conta = {m: 0 for m in MESES}
        for _, r in res:
            m = (r.get("extra") or "").strip().lower()
            if m in conta:
                conta[m] += 1
        extra = min(MESES, key=lambda m: (conta[m], MESES.index(m)))
    elif cfg.get("extra") == "time":
        extra = "seu time"
    if intel:
        uso = {"normal": "estado Normal; nenhum desvio. Sugestão equilibrada",
               "observacao": "estado Observação (pequeno desvio, sem significância). Sugestão equilibrada",
               "investigacao": "estado Investigação. Um desvio do passado não vira recomendação: sugestão equilibrada até haver confirmação em dados novos, e mesmo assim só como informação",
               "confirmacao": "estado Confirmação independente. O desvio foi confirmado em concursos posteriores, mas descreve o passado e pode cessar (troca de equipamento, por exemplo). A sugestão continua equilibrada; veja os detalhes na Inteligência",
               "normalizacao": "estado Normalização: o desvio identificado antes não se repetiu nos concursos novos (o que não prova que ele não exista). Sugestão equilibrada"
               }.get(intel.get("estado"), "Sugestão equilibrada")
        base_intel = {"id": intel.get("id"), "estado": intel.get("estado"), "n": intel.get("n"),
                      "feito_em": intel.get("feito_em"), "uso": uso}
    else:
        base_intel = None
    return {"concurso": conc, "dezenas": melhor, "extra": extra, "criado_em": agora(),
            "base_n": len(draws), "base_ate": res[-1][0], "nota": round(melhor_s, 2), "origem": "gerado",
            "modelo": "revisa30-v1" if fixas else "equilibrada-v1", "fixas": fixas,
            "inteligencia": base_intel}


# ---------------------------------------------------------------- conferencia
# ---------------------------------------------------------------- Loteria Federal (bilhetes)
FED_SUGESTAO_MAX = 83999   # menor emissao atual e 84 mil: numeros ate 83999 existem em qualquer extracao
# ordem usada so quando o rateio nao informa valores; com valores, vale a faixa que paga mais
FED_FAIXAS = ["principal", "aproximacao", "milhar", "centena", "dezena", "dezena_final", "unidade"]


def _valor_faixa(tipo, n, rateio):
    for f in rateio or []:
        nomef = (f.get("faixa") or "").lower()
        if not isinstance(f.get("premio"), (int, float)):
            continue
        if tipo == "principal":
            ok = nomef.startswith(f"{n}º") or nomef.startswith(f"{n}o ") or f"{n}º prêmio" in nomef or f"{n}º premio" in nomef
        elif tipo == "dezena_final":
            ok = "final" in nomef or "finais" in nomef
        elif tipo == "dezena":
            ok = "dezena" in nomef and "final" not in nomef and "finais" not in nomef
        elif tipo == "aproximacao":
            ok = "aproxima" in nomef and (n != 1 or "2º" not in nomef)
        else:
            ok = tipo in nomef
        if ok:
            return f["premio"]
    return None


def bilhete_ok(x):
    t = "".join(ch for ch in str(x or "") if ch.isdigit())
    if not t or len(t) > 5 or int(t) == 0:
        raise ValueError("Bilhete da Federal: número de 00001 a 99999")
    return t.zfill(5)


def novo_bilhete_federal(db, numero, concurso, fracoes=1, nome="", qtd=1):
    fr = max(1, min(int(fracoes or 1), 10))
    qtd = max(1, min(int(qtd or 1), 12))
    j = {"id": f"federal-{int(time.time() * 1000)}-{random.randint(100, 999)}", "nome": (nome or "").strip()[:60],
         "bilhete": bilhete_ok(numero), "fracoes": fr, "concursos": [int(concurso) + i for i in range(qtd)],
         "criado_em": agora(), "conferencias": {}}
    lot(db, "federal")["jogos"].append(j)
    return j


def avaliar_federal(bilhete, r, fracoes=10):
    """Regras da Caixa: 5 premios; milhar, centena ou dezena de qualquer um deles; aproximacao anterior e
    posterior ao 1o premio; dezena final igual a uma das 3 anteriores ou 3 posteriores a do 1o premio
    (exceto os da aproximacao); unidade do 1o premio. Lista todas as coincidencias, a mais valiosa primeiro."""
    b = bilhete_ok(bilhete)
    P = [str(p).zfill(5)[-5:] for p in r["dezenas"]][:5]
    ac = []
    for i, p in enumerate(P):
        if b == p:
            ac.append(("principal", i + 1, f"{i + 1}º prêmio"))
    for i, p in enumerate(P):
        if b == p:
            continue
        if b[-4:] == p[-4:]:
            ac.append(("milhar", i + 1, f"milhar do {i + 1}º prêmio"))
        elif b[-3:] == p[-3:]:
            ac.append(("centena", i + 1, f"centena do {i + 1}º prêmio"))
        elif b[-2:] == p[-2:]:
            ac.append(("dezena", i + 1, f"dezena do {i + 1}º prêmio"))
    aprox = False
    if P:
        p1 = int(P[0])
        if int(b) in (p1 - 1, p1 + 1):
            aprox = True
            ac.append(("aproximacao", 1, f"aproximação {'anterior' if int(b) == p1 - 1 else 'posterior'} ao 1º prêmio"))
        finais = {(p1 % 100 + k) % 100 for k in (-3, -2, -1, 1, 2, 3)}
        if not aprox and int(b[-2:]) in finais:
            ac.append(("dezena_final", 1, "dezena final próxima à do 1º prêmio"))
        if b != P[0] and b[-1] == P[0][-1]:
            ac.append(("unidade", 1, "unidade do 1º prêmio"))
    rat = r.get("rateio") or []
    ac = [(t, n, txt, _valor_faixa(t, n, rat)) for t, n, txt in ac]
    if any(x[3] for x in ac):
        ac.sort(key=lambda x: (-(x[3] or 0), FED_FAIXAS.index(x[0]), x[1]))
    else:
        ac.sort(key=lambda x: (FED_FAIXAS.index(x[0]), x[1]))
    melhor = ac[0] if ac else None
    valor = melhor[3] if melhor else None
    quase = None
    if not melhor or melhor[0] not in ("principal",):
        for i, p in enumerate(P):
            dif = sum(1 for x, y in zip(b, p) if x != y)
            if dif == 1:
                quase = f"um algarismo diferente do {i + 1}º prêmio ({p})"; break
    return {"bilhete": b, "premiado": bool(melhor), "melhor": melhor[2] if melhor else None,
            "tipo": melhor[0] if melhor else None, "todos": [a[2] for a in ac],
            "premio_bilhete_inteiro": valor, "premio_suas_fracoes": round(valor * fracoes / 10, 2) if valor else None,
            "fracoes": fracoes, "quase": quase, "em": agora()}


def conferir_federal(L):
    msgs = []
    for j in L.get("jogos", []):
        for c in j["concursos"]:
            r = L["resultados"].get(str(c))
            if not r or str(c) in j["conferencias"]:
                continue
            v = avaliar_federal(j["bilhete"], r, j.get("fracoes", 1))
            j["conferencias"][str(c)] = v
            if v["premiado"]:
                sinal = f"PREMIADO! {v['melhor']}" + (f" {brl(v['premio_suas_fracoes'])}" if v["premio_suas_fracoes"] else "")
            elif v["quase"]:
                sinal = f"QUASE! {v['quase']}"
            else:
                sinal = "não premiado"
            m = f"Federal {c}: bilhete {v['bilhete']} · {sinal}"
            msgs.append(m)
            log("  " + m)
    return msgs


def sugerir_federal(n=5):
    rng = random.SystemRandom()
    return [f"{x:05d}" for x in rng.sample(range(1, FED_SUGESTAO_MAX + 1), n)]


def brl(v):
    return ("R$ " + f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")) if isinstance(v, (int, float)) else ""


def conferir_lot(L, cfg):
    """Confere sugestoes e jogos do usuario que ja tem resultado. Devolve as mensagens novas."""
    msgs = []
    for sg in L["sugestoes"]:
        r = L["resultados"].get(str(sg["concurso"]))
        if r and not sg.get("conferido"):
            sg["conferido"] = avaliar(cfg, sg["dezenas"], sg.get("extra"), r)
    for j in L["jogos"]:
        for c in j["concursos"]:
            r = L["resultados"].get(str(c))
            if not r or str(c) in j["conferencias"]:
                continue
            v = avaliar(cfg, j["dezenas"], j.get("extra"), r)
            j["conferencias"][str(c)] = v
            sinal = "PREMIADO!" if v["premiado"] else (
                "QUASE! faltou 1 acerto para premiar" if v["acertos"] == cfg["premio_min"] - 1 else "não premiado")
            if v["extra_ok"]:
                sinal += " · acertou o " + ("Mês da Sorte" if cfg.get("extra") == "mes" else "Time do Coração")
            m = f"{cfg['nome']} {c}: {v['acertos']} acertos · {sinal} {brl(v['premio_por_aposta'])}".strip()
            msgs.append(m)
            log("  " + m)
    return msgs


# ---------------------------------------------------------------- saidas
LOG = []


def log(m):
    LOG.append(m)
    try:
        print(m)
    except Exception:
        pass


def fmt(d, lo=1):
    return " ".join(f"{x:02d}" for x in d)


def agenda_lista(db):
    out = []
    for slug, nome in TODAS.items():
        p = (db["loterias"].get(slug) or {}).get("proximo") or {}
        out.append({"slug": slug, "nome": nome, "concurso": p.get("concurso"), "data": p.get("data"),
                    "estimativa": p.get("estimativa")})
    def chave(l):
        try:
            return datetime.strptime(l["data"], "%d/%m/%Y")
        except Exception:
            return datetime.max
    return sorted(out, key=chave)


def agenda(db):
    log("\nPróximos sorteios (data informada pela Caixa):")
    for l in agenda_lista(db):
        log(f"  {l['data'] or '—':<11} {l['nome']:<13} concurso {str(l['concurso'] or '—'):<6} {brl(l['estimativa'])}")


def status(db, slug):
    cfg, L = JOGOS[slug], lot(db, slug)
    log(f"\n{cfg['nome']}: {len(L['resultados'])} concursos guardados")
    for c, r in ordenados(L)[-5:]:
        log(f"  {c}  {fmt(r['dezenas'])}  {r.get('extra') or ''}")
    for a in L["analises"][-5:]:
        log(f"  análise n={a['n']:<4} qui² p={a['qui_quadrado']['p_monte_carlo']:<6} "
            f"repet. p={a['repeticao']['p_monte_carlo']:<6} autocorr p={a['autocorrelacao_somas']['p_monte_carlo']:<6} {a['conclusao']}")
    for j in L["jogos"][-8:]:
        conf = ", ".join(f"{c}: {v['acertos']} ac." for c, v in j["conferencias"].items()) or "aguardando"
        log(f"  meu jogo {j['concursos'][0]}{'+' if len(j['concursos']) > 1 else ''}: {fmt(j['dezenas'])} -> {conf}")


# ---------------------------------------------------------------- principal
def proximo_concurso(L):
    return (L.get("proximo") or {}).get("concurso") or (max(int(c) for c in L["resultados"]) + 1 if L["resultados"] else None)


def rodar(db, slugs, etapas, sims=None, gravar=True):
    novidades = []
    if "atualizar" in etapas:
        log("Atualizando resultados...")
        atualizar(db, slugs)
        if gravar:
            salvar(db)
    if "conferir" in etapas:
        log("\nConferindo jogos...")
        for s in slugs:
            novidades += conferir_lot(lot(db, s), JOGOS[s])
        novidades += conferir_federal(lot(db, "federal"))
        if not novidades:
            log("  nada novo para conferir")
    if "analisar" in etapas or "gerar" in etapas:
        log("\nAnalisando (todo o histórico) e gerando sugestões:")
    for s in slugs:
        cfg, L = JOGOS[s], lot(db, s)
        if "analisar" in etapas:
            res_ = ordenados(L)[-JANELA:]
            chave = assinatura_res(res_) if res_ else None
            ult = L["analises"][-1] if L["analises"] else None
            an = analisar_lot(L, cfg, sims) if chave and (not ult or ult.get("assinatura") != chave) else None
            if an:
                an["assinatura"] = chave
                L["analises"].append(an)  # uma analise por concurso novo; as antigas ficam
        if "gerar" in etapas and L["resultados"]:
            prox = proximo_concurso(L)
            if not any(a["concurso"] == prox for a in L["sugestoes"]):
                novo = gerar_lot(L, cfg, prox)
                if novo:
                    L["sugestoes"].append(novo)
            sg = next(a for a in reversed(L["sugestoes"]) if a["concurso"] == prox)
            an = L["analises"][-1] if L["analises"] else None
            info = f"base {an['n']} concursos · {an['conclusao']}" if an else ""
            log(f"  {cfg['nome']:<13} {prox}: {fmt(sg['dezenas'])}"
                + (f" + {sg['extra']}" if sg.get("extra") else "") + f"\n  {'':<13} {info}")
    if gravar:
        salvar(db)
    if "agenda" in etapas:
        agenda(db)
    return novidades


def main(argv=None):
    ap = argparse.ArgumentParser(description="Loterias Caixa: coleta, análise e jogos sugeridos", add_help=False)
    ap.add_argument("comando", nargs="?", default="tudo",
                    choices=["tudo", "atualizar", "conferir", "analisar", "gerar", "agenda", "status"])
    ap.add_argument("loteria", nargs="?", help="ex.: megasena (para status)")
    ap.add_argument("--so", help="lista separada por vírgula, ex.: megasena,quina")
    ap.add_argument("--sims", type=int, help="nº de simulações Monte Carlo (padrão automático)")
    ap.add_argument("--repetir", type=float, help="roda de novo a cada N horas (deixe a janela aberta)")
    ap.add_argument("--ajuda", "-h", action="help")
    a = ap.parse_args(argv)
    slugs = [s for s in (a.so.split(",") if a.so else JOGOS) if s in JOGOS]
    etapas = {"tudo": ["atualizar", "conferir", "analisar", "gerar", "agenda"],
              "agenda": ["atualizar", "agenda"]}.get(a.comando, [a.comando])
    while True:
        db = carregar()
        if a.comando == "status":
            for s in ([a.loteria] if a.loteria in JOGOS else slugs):
                status(db, s)
        else:
            rodar(db, slugs, etapas, a.sims)
        if not a.repetir:
            break
        log(f"\nPróxima execução em {a.repetir} h ({agora()})")
        time.sleep(a.repetir * 3600)


if __name__ == "__main__":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
    except Exception:
        pass
    main()
