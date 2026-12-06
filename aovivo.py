"""Sorteio ao vivo.

A API da Caixa nao publica bola por bola: o resultado aparece completo, minutos depois do sorteio.
Por isso este modulo faz tres coisas:
  1. vigia a API a cada 30 s a partir do horario do sorteio (por ate 4 h), so das loterias que sorteiam hoje;
     quando o concurso novo aparece, dispara a atualizacao normal do app (que grava e confere os bilhetes);
  2. guarda as bolas que o usuario marca enquanto assiste a transmissao (conferencia instantanea, nao oficial);
  3. monta o painel da aba "Ao vivo".
"""
import json, os, threading, time, traceback
from datetime import datetime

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
                        alvos.append((slug, int(p["concurso"])))
            for slug, conc in alvos:
                v = VIGIA.setdefault(slug, {"consultas": 0})
                if v.get("concurso") != conc:
                    v.update(consultas=0, concurso=conc, erro=None, achou_em=None)
                if agora - v.get("ultima", 0) < CONSULTA_SEG:
                    continue
                v["ultima"] = agora
                v["consultas"] += 1
                r = M.baixar(slug)
                if not r:
                    v["erro"] = M.ultimo_erro.get(slug) or "sem resposta"
                    continue
                v["erro"] = None
                v["concurso_api"] = int(r["concurso"])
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
