#!/usr/bin/env python3
"""Testes de integracao do modulo Pos-sorteio (e da preservacao dos motores).

Roda tudo numa copia temporaria do app: NAO toca na pasta dados/ de verdade e nao acessa a internet.
Uso (na pasta do app):   python testar_posanalise.py
Sai com codigo 0 se todos os testes passarem.
"""
import hashlib, importlib, json, os, shutil, subprocess, sys, tempfile

SHA_MOTORES_MARCO = "6819c3c865e0c66e950962e4e282ca6680bfc76630bba4911b2d1c924736ac43"   # estatistica.py, marco 05/12/2026
AQUI = os.path.dirname(os.path.abspath(__file__))


def principal():
    tmp = tempfile.mkdtemp(prefix="teste_posanalise_")
    for f in os.listdir(AQUI):
        if f.endswith(".py"):
            shutil.copy(os.path.join(AQUI, f), tmp)
    r = subprocess.run([sys.executable, "-I", os.path.join(tmp, os.path.basename(__file__)), "--dentro"], cwd=tmp)
    shutil.rmtree(tmp, ignore_errors=True)
    return r.returncode


def dentro():
    sys.path.insert(0, os.getcwd())
    import loterias as M
    resultados = []

    def ok(nome, cond, detalhe=""):
        resultados.append(cond)
        print(("  OK      " if cond else "  FALHOU  ") + nome + (f"  ({detalhe})" if detalhe and not cond else ""))

    ARQ = os.path.join(M.PASTA, "dados", "posanalise.json")

    def novo_P():
        import posanalise as P
        return importlib.reload(P)

    def edita(f):
        d = json.load(open(ARQ, encoding="utf-8")); f(d)
        json.dump(d, open(ARQ, "w", encoding="utf-8"), ensure_ascii=False)

    print("Motores")
    sha = hashlib.sha256(open("estatistica.py", "rb").read()).hexdigest()
    ok("estatistica.py idêntico ao do marco de 05/12/2026", sha == SHA_MOTORES_MARCO, sha)

    print("Conferência e regras de contagem")
    db = {"versao": 2, "loterias": {}}
    mg = M.lot(db, "megasena")
    datas = ["01/12/2026", "02/12/2026", "03/12/2026", "04/12/2026"]
    for i, c in enumerate(range(3091, 3095)):
        M.guardar_resultado(mg, {"concurso": c, "data": datas[i], "dezenas": [1 + i, 10, 20, 30, 40, 50]}, "megasena")
        j = M.novo_jogo(db, "megasena", [1, 2, 3, 10, 20, 60], c, 1, None, f"J{c}"); j["criado_em"] = "2026-11-30 10:00"
    tarde = M.novo_jogo(db, "megasena", [1, 10, 20, 30, 40, 50], 3091, 1, None, "depois"); tarde["criado_em"] = "2026-12-01 23:00"
    P = novo_P()
    regs, U, p = P.registros(mg, "megasena", 3091, mg["resultados"]["3091"])
    j1 = next(x for x in regs if x["nome"] == "J3091")
    ok("acertos = interseção das dezenas", j1["acertos"] == 3, j1["acertos"])
    ok("expectativa hipergeométrica n·K/U", abs(j1["esperado"] - 0.6) < 1e-9, j1["esperado"])
    ok("bilhete feito depois do sorteio não conta", not next(x for x in regs if x["nome"] == "depois")["antes_do_sorteio"])

    print("Cadeia de selos")
    P.registrar(db, "teste")
    ok("cadeia íntegra após registrar", P.verificar()[0], P.verificar()[1])
    bom = ARQ + ".bom"; shutil.copy(ARQ, bom)
    ultimo = max(P.DADOS["relatorios"], key=lambda k: P.DADOS["relatorios"][k]["sequencia"])
    edita(lambda d: d["relatorios"].pop(ultimo)); P = novo_P()
    ok("exclusão do último relatório é detectada", not P.verificar()[0])
    shutil.copy(bom, ARQ); edita(lambda d: d["relatorios"].pop("megasena:3092")); P = novo_P()
    ok("exclusão de um relatório do meio é detectada", not P.verificar()[0])
    shutil.copy(bom, ARQ); edita(lambda d: d["relatorios"]["megasena:3091"]["registros"][0].update(acertos=6)); P = novo_P()
    ok("alteração de conteúdo é detectada", not P.verificar()[0])
    antes = open(ARQ, encoding="utf-8").read()
    M.guardar_resultado(mg, {"concurso": 3095, "data": "05/12/2026", "dezenas": [5, 11, 21, 31, 41, 51]}, "megasena")
    M.novo_jogo(db, "megasena", [1, 2, 3, 4, 5, 6], 3095, 1, None, "J3095")["criado_em"] = "2026-11-30 10:00"
    ok("cadeia adulterada bloqueia novas gravações", P.registrar(db, "teste") == [] and open(ARQ, encoding="utf-8").read() == antes)
    shutil.copy(bom, ARQ); edita(lambda d: d["relatorios"]["megasena:3091"]["selo"].update(selado_depois=True)); P = novo_P()
    ok("alteração dos metadados do selo é detectada", not P.verificar()[0])
    backups = sorted(os.listdir(P.BACKUPS))
    shutil.copy(os.path.join(P.BACKUPS, backups[-1]), ARQ); P = novo_P()
    ok("recuperação pela cópia de segurança", P.verificar()[0] and P.registrar(db, "teste") == ["megasena:3095"])

    print("Validação e correções")
    mg["resultados"]["3096"] = {"dezenas": [1, 2, 3, 4, 5], "data": "06/12/2026"}
    M.novo_jogo(db, "megasena", [1, 2, 3, 4, 5, 6], 3096, 1, None, "J3096")["criado_em"] = "2026-11-30 10:00"
    P.registrar(db, "teste")
    ok("resultado inválido não é selado (fica pendente)", "megasena:3096" not in P.DADOS["relatorios"] and "megasena:3096" in P.DADOS["pendentes"])
    mg["resultados"]["3092"]["dezenas"] = [2, 10, 20, 30, 40]
    P.registrar(db, "teste")
    ok("correção inválida não é selada", not P.DADOS["correcoes"] and "megasena:3092:correcao" in P.DADOS["pendentes"])
    mg["resultados"]["3092"]["dezenas"] = [2, 10, 20, 30, 40, 59]
    for _ in range(3):
        P.registrar(db, "teste")
    ok("correção válida registrada uma única vez e selada", len(P.DADOS["correcoes"]) == 1 and P.verificar()[0])
    falhas = lambda dz: [v["teste"] for v in P.validar("megasena", 1, {"dezenas": dz, "data": "05/12/2026"}) if not v["ok"]]
    ok('"01" e 1 contam como repetição', "sem dezenas repetidas" in falhas(["01", 1, 10, 20, 30, 40]))
    ok("valor não numérico reprova sem erro", "dezenas numéricas" in falhas(["01", "xx", 10, 20, 30, 40]))

    print("Fontes externas e arquivo")
    import aovivo as V
    mg["resultados"]["3097"] = {"dezenas": [7, 17, 27, 37, 47, 57], "data": "06/12/2026", "detectado_em": "2026-12-06T11:20:00"}
    M.novo_jogo(db, "megasena", [7, 8, 9, 10, 11, 12], 3097, 1, None, "J3097")["criado_em"] = "2026-11-30 10:00"
    V.HIST["megasena:3097"] = {"provisorio": None, "fontes": {
        "A": {"estado": "achou", "dezenas": [7, 17, 27, 37, 47, 57]},
        "B": {"estado": "achou", "dezenas": ["7", "x", 27, 37, 47, 57]},
        "C": {"estado": "sem números ainda"}}}
    try:
        P.registrar(db, "teste"); t = {n: f["tipo"] for n, f in P.relatorio("megasena:3097")["fontes"].items()}
        ok("leitura malformada de fonte não derruba o relatório", t == {"A": "igual", "B": "conteudo_diferente", "C": "sem_publicacao"}, t)
    except Exception as e:
        ok("leitura malformada de fonte não derruba o relatório", False, repr(e))
    open(ARQ, "w").write('{"relatorios": {quebrado')
    P = novo_P(); P.registrar(db, "teste")
    ok("arquivo ilegível: somente leitura, sem gravar por cima", bool(P.ERRO_CARGA) and open(ARQ).read().startswith('{"relatorios": {quebrado'))

    n_ok = sum(resultados)
    print(f"\n{n_ok} de {len(resultados)} testes passaram.")
    return 0 if n_ok == len(resultados) else 1


if __name__ == "__main__":
    sys.exit(dentro() if "--dentro" in sys.argv else principal())
