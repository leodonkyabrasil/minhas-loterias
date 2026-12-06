"""Sorteio ao vivo.

A API da Caixa nao publica bola por bola: o resultado aparece completo, minutos depois do sorteio.
Por isso este modulo faz tres coisas:
  1. vigia a API a cada 30 s a partir do horario do sorteio (por ate 4 h), so das loterias que sorteiam hoje;
     quando o concurso novo aparece, dispara a atualizacao normal do app (que grava e confere os bilhetes);
  2. guarda as bolas que o usuario marca enquanto assiste a transmissao (conferencia instantanea, nao oficial);
  3. monta o painel da aba "Ao vivo".
"""
import html as _html, json, os, re, threading, time, traceback
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from urllib.request import Request, urlopen

import loterias as M

ARQ = os.path.join(M.PASTA, "dados", "aovivo.json")
CONSULTA_SEG = 30          # intervalo entre consultas a Caixa durante o sorteio
JANELA_H = 4               # por quanto tempo depois do horario continua vigiando
COR_FEDERAL = "#2563eb"
VIGIA = {}                 # slug -> {"ultima", "consultas", "erro", "concurso", "concurso_api", "achou_em"}
_lock = threading.Lock()


def _carregar():
    try:
        with open(ARQ, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


MARC = _carregar()         # "slug:concurso" -> {"bolas": [...na ordem marcada...], "em": iso}


def _salvar():
    os.makedirs(os.path.dirname(ARQ), exist_ok=True)
    # guarda so os ultimos 60 concursos marcados
    for k in sorted(MARC, key=lambda k: MARC[k].get("em", ""))[:-60]:
        MARC.pop(k, None)
    M.gravar_seguro(ARQ, json.dumps(MARC, ensure_ascii=False))


# ------------------------------------------------------------------ fontes nao oficiais (2 confirmacoes)
# Paginas com endereco previsivel por concurso. Jornais costumam criar a materia antes do sorteio e
# preencher os numeros na hora; agregadores publicam logo depois. Nenhuma e oficial: o app so usa um
# resultado nao oficial quando DUAS fontes diferentes trazem exatamente as mesmas dezenas.
NOMES_URL = {"megasena": "mega-sena", "lotofacil": "lotofacil", "quina": "quina", "lotomania": "lotomania",
             "timemania": "timemania", "diadesorte": "dia-de-sorte"}
# padroes de endereco observados nas publicacoes de 06/12/2026 (Lotofacil 3847 e Mega-Sena 3095)
FONTES_WEB = [
    ("Valor Final", "https://valorfinal.com.br/loterias/{n}/concurso/{c}"),
    ("Olhar Digital", "https://olhardigital.com.br/{aaaa}/{mm}/{dd}/internet-e-redes-sociais/resultado-da-{n}-de-hoje-veja-numeros-e-ganhadores-do-concurso-{c}-{dia}-{dd}-{mm}/"),
    ("Mix Vale", "https://www.mixvale.com.br/{aaaa}/{mm}/{dd}/resultado-{n}-{c}-{dd}-{mm}-{aaaa}/"),
    ("Jovem Pan", "https://jovempan.com.br/economia/resultado-da-{n}-{c}/"),
    ("Lance", "https://www.lance.com.br/sites-de-apostas/resultado-da-{n}-concurso-{c}-{dd}-de-{mes}.html"),
]
DIAS_SEM = ["segunda", "terca", "quarta", "quinta", "sexta", "sabado", "domingo"]
MESES = ["janeiro", "fevereiro", "marco", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro",
         "novembro", "dezembro"]
WEB_SEG = 45               # intervalo entre consultas as fontes nao oficiais
FONTES = {}                # slug -> {nome: {"estado", "dezenas", "em"}}
PROV = {}                  # slug -> {"concurso", "dezenas", "fontes", "em"}  (resultado nao oficial confirmado)
HIST = {}                  # "slug:concurso" -> {"provisorio", "fontes"}  (guardado para o relatorio pos-sorteio)


def historico(slug, conc):
    h = HIST.get(f"{slug}:{conc}")
    if h:
        return h
    pv = PROV.get(slug)
    v = VIGIA.get(slug) or {}
    if v.get("concurso") == conc:
        return {"provisorio": pv if pv and pv["concurso"] == conc else None, "fontes": dict(FONTES.get(slug) or {})}
    return {}
ESTATISTICA = ("mais sortead", "menos sortead", "mais saem", "atrasad", "frequên", "frequen", "quentes", "frias",
               "estatíst", "estatist", "palpite", "sugest", "aposta", "bolão", "bolao")
UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0 Safari/537.36"
_RUN = re.compile(r"(?<![\d/.,])\d{1,3}(?:(?:\s*(?:[–—\-,;|·•]|\be\b)\s*|\s+)\d{1,3}(?![\d/]))+")


def _texto(url):
    req = Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml", "Accept-Language": "pt-BR,pt"})
    with urlopen(req, timeout=12) as r:
        bruto = r.read(1_500_000).decode("utf-8", "replace")
    bruto = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", bruto)
    bruto = re.sub(r"(?s)<[^>]+>", "\n", bruto)
    return _html.unescape(bruto)


def extrair(texto, conc, cfg, passados):
    """Primeira sequencia de K dezenas validas depois da 1a mencao ao concurso, que nao seja um resultado
    ja conhecido (as materias tambem listam os concursos anteriores)."""
    pos = texto.find(str(conc))
    if pos < 0:
        return None, "página sem o concurso", None
    for m in _RUN.finditer(texto, pos):
        antes = texto[max(0, m.start() - 80):m.start()].lower()
        if any(p in antes for p in ESTATISTICA):   # "mais sorteadas", "atrasadas" etc. nao sao o resultado
            continue
        nums = [int(x) for x in re.findall(r"\d{1,3}", m.group(0))]
        for i in range(0, len(nums) - cfg["K"] + 1):   # a sequencia pode vir colada a outros numeros
            seq = nums[i:i + cfg["K"]]
            if len(set(seq)) != cfg["K"] or not all(cfg["lo"] <= x <= cfg["hi"] for x in seq):
                continue
            if frozenset(seq) in passados:
                continue
            if len(nums) == cfg["K"] or i == 0:
                return sorted(seq), "achou", seq
    return None, "sem números ainda", None


def consultar_web(slug, conc, passados, data):
    cfg = M.JOGOS[slug]
    est = FONTES.setdefault(slug, {})
    d = datetime.strptime(data, "%d/%m/%Y")
    campos = dict(n=NOMES_URL[slug], c=conc, aaaa=f"{d.year}", mm=f"{d.month:02d}", dd=f"{d.day:02d}",
                  dia=DIAS_SEM[d.weekday()], mes=MESES[d.month - 1])

    def uma(item):
        nome, modelo = item
        url = modelo.format(**campos)
        try:
            dz, estado, ordem = extrair(_texto(url), conc, cfg, passados)
        except Exception as e:
            dz, estado, ordem = None, ("sem página" if "404" in str(e) else "sem resposta"), None
        est[nome] = {"estado": estado, "dezenas": dz, "ordem": ordem, "em": time.time(), "url": url}
        return nome, dz

    with ThreadPoolExecutor(max_workers=len(FONTES_WEB)) as ex:
        res = list(ex.map(uma, FONTES_WEB))
    grupos = {}
    for nome, dz in res:
        if dz:
            grupos.setdefault(tuple(dz), []).append(nome)
    ordem = sorted(grupos.items(), key=lambda kv: -len(kv[1]))
    melhor = ordem[0] if ordem else None
    # aceita: 2+ fontes com as mesmas dezenas e nenhum outro grupo com 2+ (fontes em conflito = espera)
    for dz, nomes in ordem[1:]:   # quem achou outras dezenas fica marcado
        for nm in nomes:
            est[nm]["estado"] = "números diferentes"
    if melhor and len(melhor[1]) >= 2 and (len(ordem) == 1 or len(ordem[1][1]) < 2):
        atual = PROV.get(slug)
        if not atual or atual["concurso"] != conc or atual["dezenas"] != list(melhor[0]):
            PROV[slug] = {"concurso": conc, "dezenas": list(melhor[0]), "fontes": melhor[1],
                          "em": datetime.now().isoformat(timespec="seconds")}
        else:
            atual["fontes"] = melhor[1]


def hora_sorteio(slug, data):
    """Domingo 11h; Federal 20h; demais 21h (horario de Brasilia)."""
    d = datetime.strptime(data, "%d/%m/%Y")
    if d.weekday() == 6:
        return d.replace(hour=11)
    return d.replace(hour=20 if slug == "federal" else 21)


def vigiar(get_db, lock_db, disparar, ocupado):
    """Laco em segundo plano. disparar() = atualizacao completa do app; ocupado() = se ela ja esta rodando."""
    while True:
        try:
            agora = time.time()
            alvos = []
            with lock_db:
                for slug in M.COLETA:
                    L = get_db()["loterias"].get(slug) or {}
                    p = L.get("proximo") or {}
                    if not p.get("data") or not p.get("concurso"):
                        continue
                    if str(p["concurso"]) in (L.get("resultados") or {}):
                        continue
                    try:
                        t0 = hora_sorteio(slug, p["data"]).timestamp()
                    except (ValueError, TypeError):
                        continue
                    if t0 - 60 <= agora <= t0 + JANELA_H * 3600:
                        passados = {frozenset(int(x) for x in r["dezenas"]) for _, r in M.ordenados(L)[-40:]} if slug in M.JOGOS else set()
                        alvos.append((slug, int(p["concurso"]), passados, p["data"]))
            for slug, conc, passados, data in alvos:
                v = VIGIA.setdefault(slug, {"consultas": 0})
                if v.get("concurso") != conc:
                    if v.get("concurso"):   # guarda o que as fontes leram no concurso anterior
                        HIST[f"{slug}:{v['concurso']}"] = {"provisorio": PROV.get(slug), "fontes": dict(FONTES.get(slug) or {})}
                    v.update(consultas=0, concurso=conc, erro=None, achou_em=None, ultima_web=0)
                    FONTES.pop(slug, None); PROV.pop(slug, None)
                if slug in M.JOGOS and agora - v.get("ultima_web", 0) >= WEB_SEG:
                    v["ultima_web"] = agora
                    threading.Thread(target=consultar_web, args=(slug, conc, passados, data), daemon=True).start()
                if agora - v.get("ultima", 0) < CONSULTA_SEG:
                    continue
                v["ultima"] = agora
                v["consultas"] += 1
                r = M.baixar(slug, conc)            # pelo numero: nao depende do cache do "ultimo"
                if not (r and int(r.get("concurso") or 0) == conc and r.get("dezenas")):
                    r = M.baixar(slug)
                est = FONTES.setdefault(slug, {})
                if not r:
                    v["erro"] = M.ultimo_erro.get(slug) or "sem resposta"
                    est["Caixa (oficial)"] = {"estado": "sem resposta", "em": agora}
                    continue
                v["erro"] = None
                v["concurso_api"] = int(r["concurso"])
                nome_of = "Caixa (oficial)" if r.get("fonte") == "caixa" else "Espelho da Caixa"
                est[nome_of] = {"estado": "publicou" if int(r["concurso"]) >= conc else f"ainda no {r['concurso']}", "em": agora,
                                "dezenas": r.get("dezenas") if int(r["concurso"]) >= conc else None}
                if int(r["concurso"]) >= conc and r.get("dezenas"):
                    v["achou_em"] = agora
                    if not ocupado():
                        threading.Thread(target=disparar, daemon=True).start()
        except Exception:
            traceback.print_exc()
        time.sleep(5)


def _iso(ts):
    return datetime.fromtimestamp(ts).isoformat(timespec="seconds") if ts else None


def painel(db):
    hoje = datetime.now().strftime("%d/%m/%Y")
    agora = time.time()
    cards, proximos = [], []
    for slug in list(M.JOGOS) + ["federal"]:
        L = db["loterias"].get(slug)
        if not L:
            continue
        cfg = M.JOGOS.get(slug)
        nome = cfg["nome"] if cfg else M.FEDERAL["nome"]
        cor = cfg["cor"] if cfg else COR_FEDERAL
        p = L.get("proximo") or {}
        res = L.get("resultados") or {}
        ult = max(res, key=int) if res else None
        r = res.get(ult) if ult else None
        card = None
        if r and r.get("data") == hoje:
            conc = int(ult)
            card = {"status": "publicado", "concurso": conc,
                    "resultado": {"dezenas": r["dezenas"], "ordem": r.get("ordem"), "extra": r.get("extra"),
                                  "detectado_em": r.get("detectado_em"), "acumulou": r.get("acumulou"),
                                  "rateio": (r.get("rateio") or [])[:3]}}
        elif p.get("data") == hoje and p.get("concurso"):
            conc = int(p["concurso"])
            t0 = hora_sorteio(slug, hoje).timestamp()
            card = {"status": "aguardando" if agora < t0 else "sorteando", "concurso": conc,
                    "estimativa": p.get("estimativa")}
            pv = PROV.get(slug)
            if card["status"] == "sorteando" and pv and pv["concurso"] == conc:
                card.update(status="provisorio", resultado={"dezenas": pv["dezenas"], "ordem": None, "extra": None,
                                                              "detectado_em": pv["em"], "fontes": pv["fontes"]})
        if card is None:
            if p.get("data") and p.get("concurso"):
                try:
                    proximos.append({"slug": slug, "nome": nome, "cor": cor, "concurso": p["concurso"], "data": p["data"],
                                     "hora_ms": int(hora_sorteio(slug, p["data"]).timestamp() * 1000),
                                     "estimativa": p.get("estimativa")})
                except (ValueError, TypeError):
                    pass
            continue
        conc = card["concurso"]
        v = VIGIA.get(slug) or {}
        card.update(slug=slug, nome=nome, cor=cor, data=hoje,
                    hora_ms=int(hora_sorteio(slug, hoje).timestamp() * 1000),
                    K=cfg["K"] if cfg else 5, lo=cfg["lo"] if cfg else 0, hi=cfg["hi"] if cfg else 99999,
                    premio_min=cfg["premio_min"] if cfg else None, extra_tipo=cfg.get("extra") if cfg else None,
                    vigia={"ultima": _iso(v.get("ultima")), "consultas": v.get("consultas", 0), "erro": v.get("erro"),
                           "concurso_api": v.get("concurso_api")} if v.get("concurso") == conc else None,
                    manual=MARC.get(f"{slug}:{conc}"),
                    fontes=[{"nome": n, "estado": e["estado"], "ha_seg": int(agora - e["em"])}
                            for n, e in (FONTES.get(slug) or {}).items()] if card["status"] != "publicado" else [],
                    jogos=[{"id": j["id"], "nome": j.get("nome") or "", "dezenas": j.get("dezenas"), "extra": j.get("extra"),
                            "bilhete": j.get("bilhete"), "fracoes": j.get("fracoes"),
                            "conferencia": (j.get("conferencias") or {}).get(str(conc))}
                           for j in L.get("jogos", []) if conc in j["concursos"]])
        cards.append(card)
    proximos.sort(key=lambda x: x["hora_ms"])
    return {"cards": sorted(cards, key=lambda c: c["hora_ms"]), "proximos": proximos[:10],
            "consulta_seg": CONSULTA_SEG, "agora_ms": int(agora * 1000)}


def marcar(slug, concurso, bolas):
    cfg = M.JOGOS.get(slug)
    if not cfg:
        raise ValueError("Marcação manual só para loterias de dezenas.")
    vistos, lista = set(), []
    for b in bolas or []:
        b = int(b)
        if not (cfg["lo"] <= b <= cfg["hi"]):
            raise ValueError(f"{b} fora do volante da {cfg['nome']}")
        if b not in vistos:
            vistos.add(b); lista.append(b)
    if len(lista) > cfg["K"]:
        raise ValueError(f"A {cfg['nome']} sorteia {cfg['K']} dezenas.")
    chave = f"{slug}:{int(concurso)}"
    with _lock:
        if lista:
            MARC[chave] = {"bolas": lista, "em": datetime.now().isoformat(timespec="seconds")}
        else:
            MARC.pop(chave, None)
        _salvar()
