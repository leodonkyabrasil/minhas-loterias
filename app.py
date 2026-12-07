#!/usr/bin/env python3
"""
Aplicativo Loterias Caixa (abre no navegador).
    python app.py          (ou dois cliques em iniciar.bat no Windows)
Roda so no seu computador, em http://127.0.0.1:8765. Fecha pelo botao "Fechar app".
"""
import copy, json, os, sys, threading, time, traceback, webbrowser
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PASTA = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, PASTA)
os.makedirs(os.path.join(PASTA, "dados"), exist_ok=True)
if sys.stdout is None or sys.stderr is None:  # pythonw (sem janela): grava em dados/app.log
    _f = open(os.path.join(PASTA, "dados", "app.log"), "a", encoding="utf-8", buffering=1)
    sys.stdout = sys.stderr = _f

import loterias as M  # noqa: E402
import inteligencia as I  # noqa: E402
import estrategia as S  # noqa: E402
import aovivo as V  # noqa: E402
import posanalise as P  # noqa: E402
import revisa as R  # noqa: E402
from urllib.parse import urlparse, parse_qs  # noqa: E402

VERSAO = "2026-12-07.1"   # muda a cada entrega; a tela compara com a dela
PORTA = 8765
INTERVALO_MIN = 30          # atualizacao normal, enquanto o app estiver aberto
APOS_SORTEIO_MIN = 10       # primeira busca: 10 min depois do horario do sorteio
INSISTIR_MIN = 5            # depois disso, tenta a cada 5 min ate a Caixa publicar o resultado
LOCK = threading.Lock()
DB = M.carregar()
M.salvar(DB)
INFO = {"atualizando": False, "ultima": None, "novidades": [], "erro": None, "log": [], "proxima": 0}


# ------------------------------------------------------------------ atualizacao
def atualizar_tudo():
    if INFO["atualizando"]:
        return
    INFO["atualizando"], INFO["erro"] = True, None
    try:
        with LOCK:
            copia = copy.deepcopy(DB)
        M.LOG.clear()
        novid = M.rodar(copia, list(M.JOGOS), ["atualizar", "conferir", "analisar", "gerar"], gravar=False)  # grava so depois de juntar
        with LOCK:  # preserva jogos cadastrados/excluidos durante a atualizacao
            antes = {s: len((DB["loterias"].get(s) or {}).get("resultados") or {}) for s in M.COLETA}
            for slug, L in copia["loterias"].items():
                atual = DB["loterias"].get(slug)
                if atual is not None:
                    L["jogos"] = atual["jogos"]
                    for c, r in atual.get("resultados", {}).items():   # ex.: baixados pelo historico no meio
                        if c not in L["resultados"]:
                            L["resultados"][c] = r
                        elif r.get("valores") and not L["resultados"][c].get("valores"):   # completados no meio
                            L["resultados"][c]["valores"] = r["valores"]
                    chave = lambda x: (x["concurso"], x.get("criado_em"), tuple(x["dezenas"]))
                    meus = {chave(x): x for x in L["sugestoes"]}
                    for sa in atual.get("sugestoes", []):
                        if chave(sa) not in meus:
                            L["sugestoes"].append(sa)
                        elif sa.get("substituida"):
                            meus[chave(sa)]["substituida"] = True
                            if sa.get("substituida_em"):
                                meus[chave(sa)]["substituida_em"] = sa["substituida_em"]
            copia["config"] = DB.get("config") or {}   # precos salvos durante a atualizacao
            DB.clear(); DB.update(copia)
            for s in M.JOGOS:
                novid += [m for m in M.conferir_lot(M.lot(DB, s), M.JOGOS[s]) if m not in novid]
            novid += [m for m in M.conferir_federal(M.lot(DB, "federal")) if m not in novid]
            try:
                P.registrar(DB, VERSAO)   # relatorio pos-sorteio de cada concurso oficial novo (gravado uma vez)
            except Exception:
                traceback.print_exc()
            M.salvar(DB)
        INFO["novidades"] = (novid + INFO["novidades"])[:30] if novid else INFO["novidades"]
        INFO["log"] = M.LOG[-80:]
        for s in M.JOGOS:   # sugestao do proximo concurso alinhada com a ultima analise da Inteligencia
            nova_sugestao(s, motivo="concurso novo")
        # qualquer alteracao da base (novo, antigo baixado, corrigido) -> Inteligencia refaz a analise
        I.checar_mudancas(lambda: DB, LOCK)
        sem = [l for l in M.LOG if "sem conexão" in l]
        if len(sem) >= len(M.TODAS):
            INFO["erro"] = "Sem conexão com a Caixa. Os dados guardados continuam valendo; tento de novo depois."
    except Exception as e:
        INFO["erro"] = f"Erro ao atualizar: {e}"
        traceback.print_exc()
    finally:
        INFO["ultima"] = M.agora()
        INFO["proxima"] = proxima_busca()
        INFO["atualizando"] = False


def hora_sorteio(data):
    """Horario habitual: domingo 11h, demais dias 21h."""
    d = datetime.strptime(data, "%d/%m/%Y")
    return d.replace(hour=11 if d.weekday() == 6 else 21)


def proxima_busca():
    """Daqui a 30 min, ou antes, se algum sorteio passar do horario e o resultado ainda nao tiver saido."""
    agora_ts = time.time()
    cand = [agora_ts + INTERVALO_MIN * 60]
    with LOCK:
        for slug, L in DB["loterias"].items():
            p = L.get("proximo") or {}
            if slug == "loteca" or not p.get("data"):
                continue
            try:
                alvo = hora_sorteio(p["data"]).timestamp() + APOS_SORTEIO_MIN * 60
            except ValueError:
                continue
            if alvo > agora_ts:
                cand.append(alvo)               # agenda a busca para logo depois do sorteio
            elif agora_ts - alvo < 24 * 3600:
                cand.append(agora_ts + INSISTIR_MIN * 60)   # ja sorteou e o resultado ainda nao veio
    return min(cand)


def laco():
    while True:  # confere o relogio a cada 15 s; tambem acorda certo depois que o PC sai da suspensao
        if not INFO["atualizando"] and time.time() >= INFO["proxima"]:
            atualizar_tudo()
        time.sleep(15)


# ------------------------------------------------------------------ ligacao Inteligencia -> Sugestoes
def nova_sugestao(slug, analise=None, motivo="nova análise da Inteligência"):
    """Refaz a sugestao do proximo concurso usando a analise mais recente da Inteligencia."""
    if slug not in M.JOGOS:
        return
    intel = I.para_sugestao(analise or I.detalhe(slug))
    with LOCK:
        L = M.lot(DB, slug)
        prox = M.proximo_concurso(L)
        if not prox:
            return
        atual = next((x for x in reversed(L["sugestoes"]) if x["concurso"] == prox and not x.get("substituida")), None)
        janela = M.ordenados(L)[-M.JANELA:]
        mesma_base = atual and atual.get("base_n") == len(janela) and atual.get("base_ate") == (janela[-1][0] if janela else None)
        mesma_intel = atual and (atual.get("inteligencia") or {}).get("id") == (intel or {}).get("id") \
            and (atual.get("inteligencia") or {}).get("estado") == (intel or {}).get("estado")
        if mesma_base and mesma_intel:
            return   # ja alinhada com a base atual e com a analise mais recente
        for x in L["sugestoes"]:
            if x["concurso"] == prox and not x.get("substituida"):
                x["substituida"] = True
                x["substituida_em"] = M.agora()
        novo = M.gerar_lot(L, M.JOGOS[slug], prox, intel=intel)
        if novo:
            novo["motivo"] = motivo
            L["sugestoes"].append(novo)
            M.salvar(DB)


I.AO_TERMINAR.append(lambda slug, a: nova_sugestao(slug, a))


# ------------------------------------------------------------------ estrategia
def ultimo_de(L):
    res = L.get("resultados") or {}
    return res[max(res, key=int)]["dezenas"] if res else None


CAL = {}   # cache do modelo de calibracao por loteria
FIN = {"rodando": None, "feitos": 0, "total": 0, "parar": False}


def modelo(slug, L):
    """Modelo de popularidade calibrado pelo rateio (recalculado quando a base muda)."""
    res = M.ordenados(L)
    chave = (len(res), res[-1][0] if res else None, sum(1 for _, r in res if (r.get("valores") or {}).get("arrecadado")))
    if CAL.get(slug, (None,))[0] != chave:
        CAL[slug] = (chave, S.calibrar(slug, M.JOGOS[slug], res, precos()[slug]))
    return CAL[slug][1]


def pop(slug, dezenas, L):
    p = S.popularidade(dezenas, M.JOGOS[slug], ultimo_de(L))
    v = S.popularidade_calibrada(modelo(slug, L), dezenas, M.JOGOS[slug], ultimo_de(L))
    if v is not None:
        p["vezes"] = v
    return p


def placar_de(slug, L):
    cfg = M.JOGOS[slug]
    sug = [{"n": len(x["dezenas"]), "acertos": x["conferido"]["acertos"], "premiado": x["conferido"]["premiado"],
            "premio": x["conferido"].get("premio_por_aposta")}
           for x in historico_sugestoes(L, cfg, limite=10 ** 9)["sugestoes_passadas"] if x["tipo"] == "antes" and x["conferido"]]
    meus = []
    for j in L["jogos"]:
        for c, v in j["conferencias"].items():
            hs = horario_do_sorteio(L, int(c))
            try:
                antes = hs and datetime.strptime(j["criado_em"], "%Y-%m-%d %H:%M") < hs
            except (KeyError, ValueError):
                antes = False
            if antes:
                meus.append({"n": len(j["dezenas"]), "acertos": v["acertos"], "premiado": v["premiado"], "premio": v.get("premio_por_aposta")})
    pr = precos()[slug]
    return {"sugestoes": S.placar(sug, cfg, pr), "jogos": S.placar(meus, cfg, pr)}


def completar_financeiro(slugs):
    """Busca arrecadacao/acumulados dos concursos guardados que nao tem esses dados (do mais novo ao mais antigo)."""
    try:
        with LOCK:
            fila = [(s, c) for s in slugs for c in sorted((c for c, r in M.lot(DB, s)["resultados"].items()
                    if not (r.get("valores") or {}).get("arrecadado")), key=int, reverse=True)]
        FIN.update(rodando=", ".join(M.JOGOS[s]["nome"] for s in slugs), feitos=0, total=len(fila), parar=False)
        for i, (s, c) in enumerate(fila, 1):
            if FIN["parar"]:
                break
            r = M.baixar(s, int(c))
            if r and r.get("valores"):
                with LOCK:
                    alvo = M.lot(DB, s)["resultados"].get(c)
                    if alvo is not None:
                        alvo["valores"] = r["valores"]
                        if r.get("rateio") and not alvo.get("rateio"):
                            alvo["rateio"] = r["rateio"]
                        if r.get("acumulou") is not None:
                            alvo["acumulou"] = r["acumulou"]
                    if i % 25 == 0:
                        M.salvar(DB)
            FIN["feitos"] = i
            time.sleep(0.35)
        with LOCK:
            M.salvar(DB)
    except Exception as e:
        INFO["erro"] = f"Completar dados financeiros: {e}"
        traceback.print_exc()
    finally:
        FIN["rodando"] = None


def precos():
    p = dict(S.PRECOS_PADRAO)
    p.update((DB.get("config") or {}).get("precos") or {})
    return p


def estrategia_estado():
    pr = precos(); out = []
    with LOCK:
        for s, cfg in M.JOGOS.items():
            L = M.lot(DB, s)
            ev = S.valor_esperado(s, cfg, M.ordenados(L), L.get("proximo"), pr[s])
            ev["nome"] = cfg["nome"]; ev["cor"] = cfg["cor"]
            out.append(ev)
    with LOCK:
        plac = {s: placar_de(s, M.lot(DB, s)) for s in M.JOGOS}
        cal = {}
        for s in M.JOGOS:
            m_ = dict(modelo(s, M.lot(DB, s))); m_.pop("medias", None); cal[s] = m_
    return {"valor_esperado": out, "precos": pr, "padrao": S.PRECOS_PADRAO, "placar": plac, "calibracao": cal, "financeiro": dict(FIN),
            "config": {s: {"nome": c["nome"], "lo": c["lo"], "hi": c["hi"], "K": c["K"], "aposta": c["aposta"],
                           "premio_min": c["premio_min"], "cor": c["cor"]} for s, c in M.JOGOS.items() if s != "lotomania"}}


# ------------------------------------------------------------------ historico de sugestoes (antes x depois do sorteio)
def horario_do_sorteio(L, concurso):
    """Horario do sorteio de um concurso: pela data do resultado publicado ou pela data informada pela Caixa."""
    r = L["resultados"].get(str(concurso)) or {}
    p = L.get("proximo") or {}
    data = r.get("data") or (p.get("data") if p.get("concurso") == concurso else None)
    try:
        return hora_sorteio(data) if data else None
    except ValueError:
        return None


def momento_sugestao(sg, L):
    """'antes' = gerada antes do horario do sorteio; 'depois' = gerada depois (mesmo sem resultado publicado);
    'indefinido' = sem data do sorteio conhecida."""
    hs = horario_do_sorteio(L, sg["concurso"])
    if not hs:
        return "indefinido"
    try:
        criada = datetime.strptime(sg["criado_em"], "%Y-%m-%d %H:%M")
    except (KeyError, ValueError):
        return "indefinido"
    return "antes" if criada < hs else "depois"


def historico_sugestoes(L, cfg, limite=12):
    """Um registro principal por concurso (a sugestao que valia no horario do sorteio) + todas as versoes.
    Nada e apagado: versoes substituidas continuam listadas com data e horario."""
    grupos = {}
    for x in L["sugestoes"]:
        grupos.setdefault(x["concurso"], []).append(x)
    linhas = []
    for conc in sorted(grupos, reverse=True):
        vs = sorted(grupos[conc], key=lambda x: x.get("criado_em", ""))
        if not any(v.get("conferido") for v in vs):
            continue
        mom = [momento_sugestao(v, L) for v in vs]
        antes = [v for v, m in zip(vs, mom) if m == "antes"]
        principal = antes[-1] if antes else vs[-1]          # a que estava valendo quando a bola girou
        tipo = "antes" if antes else ("depois" if "depois" in mom else "indefinido")
        hs = horario_do_sorteio(L, conc)
        linhas.append({
            "concurso": conc, "tipo": tipo, "sorteio_em": hs.strftime("%d/%m %Hh") if hs else None,
            "dezenas": principal["dezenas"], "conferido": principal.get("conferido"), "criado_em": principal.get("criado_em"),
            "versoes": [{"dezenas": v["dezenas"], "criado_em": v.get("criado_em"), "substituida_em": v.get("substituida_em"),
                         "substituida": bool(v.get("substituida")), "momento": m, "principal": v is principal,
                         "acertos": (v.get("conferido") or {}).get("acertos"), "motivo": v.get("motivo") or v.get("origem")}
                        for v, m in zip(vs, mom)]})
    validas = [l for l in linhas if l["tipo"] == "antes" and l["conferido"]]
    U = cfg["hi"] - cfg["lo"] + 1
    desempenho = {"concursos": len(validas), "media_acertos": round(sum(l["conferido"]["acertos"] for l in validas) / len(validas), 2) if validas else None,
                  "esperado_acaso": round(cfg["aposta"] * cfg["K"] / U, 2),
                  "ignorados_pos_sorteio": sum(1 for l in linhas if l["tipo"] != "antes")}
    return {"sugestoes_passadas": linhas[:limite], "desempenho_sugestoes": desempenho}


# ------------------------------------------------------------------ estado para a tela
def estado():
    with LOCK:
        cfgs = {s: dict({k: c[k] for k in ("nome", "lo", "hi", "K", "aposta", "premio_min", "marc", "cor")}, extra=c.get("extra"))
                for s, c in M.JOGOS.items()}
        lots = {}
        for s in M.JOGOS:
            L = M.lot(DB, s)
            res = M.ordenados(L)
            prox = M.proximo_concurso(L)
            sug = next((x for x in reversed(L["sugestoes"]) if x["concurso"] == prox and not x.get("substituida")), None)
            lots[s] = {
                "total": len(res), "proximo": L.get("proximo") or {"concurso": prox},
                "proximo_concurso": prox,
                "resultados": [{"concurso": c, **r} for c, r in reversed(res[-40:])],
                "sugestao": sug,
                "sugestao_momento": momento_sugestao(sug, L) if sug else None,
                **historico_sugestoes(L, M.JOGOS[s]),
                "analises": L["analises"][-60:],
                "jogos": L["jogos"],
                "pop_jogos": {j["id"]: pop(s, j["dezenas"], L) for j in L["jogos"]},
                "pop_sugestao": pop(s, sug["dezenas"], L) if sug else None,
                "intel": I.ultimo_resumo(s),
            }
        F = M.lot(DB, "federal")
        fres = M.ordenados(F)
        federal = {"proximo": F.get("proximo") or {}, "proximo_concurso": M.proximo_concurso(F),
                   "resultados": [{"concurso": c, **r} for c, r in reversed(fres[-10:])],
                   "jogos": F.get("jogos", []), "sugestao": F.get("sugestao_federal")}
        return {"versao": VERSAO, "precos": precos(), "federal": federal, "agora": M.agora(), "config": cfgs, "agenda": M.agenda_lista(DB), "loterias": lots,
                "meses": M.MESES, "proxima_ms": int(INFO["proxima"] * 1000), "intervalo_min": INTERVALO_MIN,
                **{k: INFO[k] for k in ("atualizando", "ultima", "novidades", "erro")}}


# ------------------------------------------------------------------ servidor
class App(BaseHTTPRequestHandler):
    def log_message(self, *a):
        pass

    def _json(self, obj, code=200):
        b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path in ("/", "/index.html"):
            with open(os.path.join(PASTA, "ui.html"), "rb") as f:
                b = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == "/api/estado":
            self._json(estado())
        elif self.path.startswith("/api/revisa"):
            slug = parse_qs(urlparse(self.path).query).get("slug", ["megasena"])[0]
            if slug not in M.JOGOS:
                return self._json({"erro": "loteria inválida"}, 400)
            with LOCK:
                L = M.lot(DB, slug)
                out = {"slug": slug, "analise": R.analisar(L, M.JOGOS[slug]), "proximo": M.proximo_concurso(L),
                       "ultimo_extra": next((j.get("extra") for j in reversed(L.get("jogos", [])) if j.get("extra")), None)}
            self._json(out)
        elif self.path == "/api/posanalise":
            with LOCK:
                out = P.analisar(DB)
            self._json(out)
        elif self.path.startswith("/api/posanalise/relatorio"):
            rid = parse_qs(urlparse(self.path).query).get("id", [""])[0]
            rel = P.relatorio(rid)
            if not rel:
                return self._json({"erro": "relatório não encontrado"}, 404)
            corpo = json.dumps(rel, ensure_ascii=False, indent=1).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Disposition", f'attachment; filename="pos_sorteio_{rid.replace(":", "_")}.json"')
            self.send_header("Content-Length", str(len(corpo)))
            self.end_headers()
            self.wfile.write(corpo)
        elif self.path == "/api/aovivo":
            with LOCK:
                out = V.painel(DB)
            self._json(out)
        elif self.path in ("/intel.js", "/vivo.js", "/federal.js", "/posanalise.js", "/revisa.js"):
            with open(os.path.join(PASTA, self.path.lstrip("/")), "rb") as f:
                b = f.read()
            self.send_response(200)
            self.send_header("Content-Type", "text/javascript; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
        elif self.path == "/api/estrategia":
            self._json(estrategia_estado())
        elif self.path.startswith("/api/intel"):
            u = urlparse(self.path); q = {k: v[0] for k, v in parse_qs(u.query).items()}
            if u.path == "/api/intel/csv":
                nome, txt = I.csv_de(q.get("id"), q.get("tipo", "resumo"))
                if not nome:
                    return self._json({"erro": "análise não encontrada"}, 404)
                b = txt.encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "text/csv; charset=utf-8")
                self.send_header("Content-Disposition", f'attachment; filename="{nome}"')
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
                return
            slug = q.get("slug", "megasena")
            if q.get("id"):
                return self._json(I.detalhe(rid=q["id"]) or {"erro": "não encontrada"})
            with LOCK:
                out = I.estado_publico(DB, slug)
            self._json(out)
        else:
            self._json({"erro": "não encontrado"}, 404)

    def do_POST(self):
        # aceita so pedidos da propria pagina do app: no PC (localhost) ou pelo endereco publico do
        # Cloudflare Tunnel (a origem tem de ser igual ao endereco pelo qual o app foi aberto)
        host = (self.headers.get("Host") or "").strip()
        permitidas = {f"http://127.0.0.1:{PORTA}", f"http://localhost:{PORTA}"}
        if host:
            permitidas |= {f"https://{host}", f"http://{host}"}
        if self.headers.get("Origin") not in permitidas | {None}:
            return self._json({"erro": "origem não permitida"}, 403)
        try:
            n = int(self.headers.get("Content-Length") or 0)
            d = json.loads(self.rfile.read(n) or b"{}")
            rota = self.path
            if rota == "/api/atualizar":
                threading.Thread(target=atualizar_tudo, daemon=True).start()
                time.sleep(0.2)
                return self._json(estado())
            if rota == "/api/revisa/gerar":
                slug = d.get("slug")
                if slug not in M.JOGOS:
                    return self._json({"erro": "loteria inválida"}, 400)
                with LOCK:
                    L = M.lot(DB, slug)
                    conc = M.proximo_concurso(L)
                    sg = M.gerar_lot(L, M.JOGOS[slug], conc, seed_extra=f"-revisa-{time.time()}", fixas=d.get("fixas") or [])
                    pop = S.popularidade(sg["dezenas"], M.JOGOS[slug]) if sg else None
                return self._json({"sugestao": sg, "popularidade": pop})
            if rota == "/api/aovivo/marcar":
                V.marcar(d.get("slug"), d.get("concurso"), d.get("bolas"))
                with LOCK:
                    out = V.painel(DB)
                return self._json(out)
            if rota == "/api/sair":
                self._json({"ok": True})
                threading.Thread(target=lambda: (time.sleep(0.5), os._exit(0)), daemon=True).start()
                return
            if rota == "/api/financeiro/completar":
                if FIN["rodando"]:
                    return self._json({"erro": "Já está completando os dados"}, 409)
                slugs = list(M.JOGOS) if d.get("slug") in (None, "", "todas") else [d["slug"]]
                if any(s not in M.JOGOS for s in slugs):
                    return self._json({"erro": "loteria inválida"}, 400)
                threading.Thread(target=completar_financeiro, args=(slugs,), daemon=True).start()
                time.sleep(0.3)
                out = estrategia_estado(); out["msg"] = "Completando dados em segundo plano"
                return self._json(out)
            if rota == "/api/financeiro/parar":
                FIN["parar"] = True
                return self._json({"ok": True, "msg": "Parando…"})
            if rota == "/api/precos":
                if d.get("slug") not in M.JOGOS:
                    return self._json({"erro": "loteria inválida"}, 400)
                v = float(str(d.get("preco")).replace(",", "."))
                if not (0.5 <= v <= 100):
                    return self._json({"erro": "Preço fora do intervalo (R$ 0,50 a R$ 100)"}, 400)
                with LOCK:
                    DB.setdefault("config", {}).setdefault("precos", {})[d["slug"]] = round(v, 2)
                    M.salvar(DB)
                out = estrategia_estado(); out["msg"] = "Preço salvo"
                return self._json(out)
            if rota == "/api/fechamento":
                if d.get("slug") not in M.JOGOS:
                    return self._json({"erro": "loteria inválida"}, 400)
                cfg = M.JOGOS[d["slug"]]
                r = S.fechamento(d.get("numeros") or [], cfg, int(d.get("k")), int(d.get("m")))
                with LOCK:
                    ult = ultimo_de(M.lot(DB, d["slug"]))
                    prox = M.proximo_concurso(M.lot(DB, d["slug"]))
                r["popularidade"] = [S.popularidade(a, cfg, ult) for a in r["apostas"]]
                r["preco"] = precos()[d["slug"]]; r["custo"] = round(len(r["apostas"]) * r["preco"], 2)
                r["custo_multipla"] = round(r["aposta_multipla_equivalente"] * r["preco"], 2)
                r["proximo_concurso"] = prox
                return self._json(r)
            if rota == "/api/fechamento/cadastrar":
                if d.get("slug") not in M.JOGOS:
                    return self._json({"erro": "loteria inválida"}, 400)
                apostas = d.get("apostas") or []
                with LOCK:
                    L = M.lot(DB, d["slug"])
                    conc = int(d.get("concurso") or M.proximo_concurso(L))
                    nome = (d.get("nome") or "Fechamento").strip()[:40]
                    for i, a in enumerate(apostas, 1):
                        M.novo_jogo(DB, d["slug"], a, conc, d.get("qtd") or 1, None, f"{nome} {i}/{len(apostas)}")
                    M.conferir_lot(L, M.JOGOS[d["slug"]])
                    M.salvar(DB)
                out = estado(); out["msg"] = f"{len(apostas)} apostas cadastradas em Meus jogos (concurso {conc})"
                return self._json(out)
            if rota == "/api/intel/rodar":
                if d.get("slug") not in I.modalidades():
                    return self._json({"erro": "modalidade inválida"}, 400)
                sims = min(max(int(d.get("sims") or 10000), 100), 1_000_000)
                I.enfileirar({"slug": d["slug"], "janela": d.get("janela") or 1000, "sims": sims,
                              "semente": d.get("semente") or None, "tempo_max": min(float(d.get("tempo_max") or 600), 7200),
                              "origem": "manual"})
                time.sleep(0.2)
                return self._json({"ok": True, "msg": "Análise na fila"})
            if rota == "/api/intel/pacote":
                nome, dados = I.pacote(d.get("id"), d.get("imagens"), DB, LOCK)
                if not nome:
                    return self._json({"erro": "análise não encontrada (os detalhes completos ficam guardados para as 40 mais recentes)"}, 404)
                self.send_response(200)
                self.send_header("Content-Type", "application/zip")
                self.send_header("Content-Disposition", f'attachment; filename="{nome}"')
                self.send_header("Content-Length", str(len(dados)))
                self.end_headers()
                self.wfile.write(dados)
                return
            if rota == "/api/intel/parar":
                I.ESTADO["parar"] = True
                if I.ESTADO["historico"]:
                    I.ESTADO["historico"]["parar"] = True
                return self._json({"ok": True, "msg": "Parando…"})
            if rota == "/api/intel/historico":
                if d.get("slug") not in I.modalidades():
                    return self._json({"erro": "modalidade inválida"}, 400)
                if I.ESTADO["historico"]:
                    return self._json({"erro": "Já existe um download de histórico em andamento"}, 409)
                threading.Thread(target=I.baixar_historico, args=(lambda: DB, LOCK, lambda: M.salvar(DB), d["slug"],
                                 min(int(d.get("alvo") or 1000), 1000), bool(d.get("lacunas"))), daemon=True).start()
                time.sleep(0.2)
                return self._json({"ok": True, "msg": "Baixando histórico em segundo plano"})
            if rota.startswith("/api/federal/"):
                with LOCK:
                    F = M.lot(DB, "federal")
                    if rota == "/api/federal/bilhete":
                        conc = int(d.get("concurso") or M.proximo_concurso(F) or 0)
                        if not conc:
                            return self._json({"erro": "informe o concurso"}, 400)
                        j = M.novo_bilhete_federal(DB, d.get("numero"), conc, d.get("fracoes") or 1, d.get("nome") or "", d.get("qtd") or 1)
                        M.conferir_federal(F)   # se o resultado desse concurso ja existir, confere na hora
                        msg = f"Bilhete {j['bilhete']} salvo para o concurso {j['concursos'][0]}" + (f" até {j['concursos'][-1]}" if len(j["concursos"]) > 1 else "")
                    elif rota == "/api/federal/excluir":
                        antes = len(F["jogos"])
                        F["jogos"] = [j for j in F["jogos"] if j["id"] != d.get("id")]
                        msg = "Bilhete excluído" if len(F["jogos"]) < antes else "Bilhete não encontrado"
                    elif rota == "/api/federal/sugestao":
                        F["sugestao_federal"] = {"numeros": M.sugerir_federal(5), "concurso": M.proximo_concurso(F), "em": M.agora()}
                        msg = "Novos números sorteados"
                    else:
                        return self._json({"erro": "não encontrado"}, 404)
                    M.salvar(DB)
                out = estado(); out["msg"] = msg
                return self._json(out)
            slug = d.get("slug")
            if slug not in M.JOGOS:
                return self._json({"erro": "loteria inválida"}, 400)
            cfg = M.JOGOS[slug]
            with LOCK:
                L = M.lot(DB, slug)
                if rota == "/api/jogos":
                    j = M.novo_jogo(DB, slug, d.get("dezenas") or [], int(d.get("concurso") or M.proximo_concurso(L)),
                                    d.get("qtd") or 1, d.get("extra"), d.get("nome") or "")
                    if d.get("modelo") == R.MODELO:   # jogo montado no Revisa 30: medido separado no Pos-sorteio
                        j["modelo"] = R.MODELO
                        j["fixas"] = sorted(int(x) for x in (d.get("fixas") or []) if int(x) in j["dezenas"])
                    msg = f"Jogo salvo para o concurso {j['concursos'][0]}" + (f" até {j['concursos'][-1]}" if len(j["concursos"]) > 1 else "")
                elif rota == "/api/jogos/excluir":
                    antes = len(L["jogos"])
                    L["jogos"] = [j for j in L["jogos"] if j["id"] != d.get("id")]
                    msg = "Jogo excluído" if len(L["jogos"]) < antes else "Jogo não encontrado"
                elif rota == "/api/sugestao/usar":
                    prox = M.proximo_concurso(L)
                    sg = next(x for x in reversed(L["sugestoes"]) if x["concurso"] == prox and not x.get("substituida"))
                    extra = sg.get("extra") if cfg.get("extra") == "mes" else None
                    M.novo_jogo(DB, slug, sg["dezenas"], prox, 1, extra, "Sugestão do app")
                    msg = f"Sugestão cadastrada em Meus jogos (concurso {prox})"
                elif rota == "/api/sugestao/outra":
                    prox = M.proximo_concurso(L)
                    for x in L["sugestoes"]:
                        if x["concurso"] == prox and not x.get("substituida"):
                            x["substituida"] = True
                            x["substituida_em"] = M.agora()
                    novo = M.gerar_lot(L, cfg, prox, seed_extra=str(time.time()), intel=I.para_sugestao(I.detalhe(slug)))
                    L["sugestoes"].append(novo)
                    msg = "Nova sugestão gerada"
                else:
                    return self._json({"erro": "rota inválida"}, 404)
                M.conferir_lot(L, cfg)
                M.salvar(DB)
            out = estado()
            out["msg"] = msg
            return self._json(out)
        except ValueError as e:
            return self._json({"erro": str(e)}, 400)
        except Exception as e:
            traceback.print_exc()
            return self._json({"erro": f"Erro: {e}"}, 500)


def main():
    url = f"http://127.0.0.1:{PORTA}/"
    srv = None
    for tentativa in range(3):
        try:
            srv = ThreadingHTTPServer(("127.0.0.1", PORTA), App)
            break
        except OSError:  # outra copia (talvez uma versao antiga) ja esta aberta: pede para ela fechar
            try:
                from urllib.request import Request, urlopen
                urlopen(Request(url + "api/sair", data=b"{}", headers={"Content-Type": "application/json"}), timeout=3)
            except Exception:
                pass
            time.sleep(2)
    if srv is None:
        webbrowser.open(url)
        return
    threading.Thread(target=laco, daemon=True).start()
    threading.Thread(target=V.vigiar, args=(lambda: DB, LOCK, atualizar_tudo, lambda: INFO["atualizando"]), daemon=True).start()
    threading.Thread(target=I.trabalhador, args=(lambda: DB, LOCK), daemon=True).start()
    threading.Thread(target=lambda: (time.sleep(3), I.checar_mudancas(lambda: DB, LOCK, "base verificada ao abrir")),
                     daemon=True).start()
    if "--sem-navegador" not in sys.argv:
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()
    print(f"Aplicativo aberto em {url}  (feche pelo botão 'Fechar app' ou Ctrl+C)")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
