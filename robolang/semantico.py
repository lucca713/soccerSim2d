"""Fase 3 - Analise semantica.

O parser ja garantiu que o programa esta ESCRITO certo (a gramatica bate).
Aqui verificamos se ele FAZ SENTIDO. Exemplos de erros que so aparecem aqui:

    correr(amarelo)             -> faltou o numero do robo
    chutar(amarelo, 1, 500)     -> potencia maxima e 100
    correr(amarelo, 2)          -> o robo 2 nunca foi conectado
    defender(amarelo, 1)        -> so o goleiro pode defender (agarrar a bola)

Para isso usamos uma TABELA DE SIMBOLOS: o dicionario 'conectados', que
guarda cada robo ja conectado e se ele e jogador ou goleiro. Andamos pelo
programa na ordem em que ele vai executar, atualizando essa tabela.
"""

from lexico import ErroCompilacao
from sintatico import Repetir

# ---------------------------------------------------------------- comandos
# Assinatura de cada comando da linguagem.
#   params     -> parametros obrigatorios
#   opcionais  -> parametros que podem ser omitidos
# Tipos de parametro:
#   time  -> nome do time (um identificador, ex: amarelo)
#   robo  -> numero do robo (inteiro de 1 a 11)
#   num   -> numero qualquer
#
# PARA CRIAR UM COMANDO NOVO: adicione ele aqui, depois no gerador.py
# (o que ele vira) e, se for um comportamento, no executor.py.
COMANDOS = {
    "conectar":    {"params": ["time", "robo"], "opcionais": [],
                    "desc": "conecta o robo no servidor"},
    "goleiro":     {"params": ["time", "robo"], "opcionais": [],
                    "desc": "conecta o robo como goleiro"},
    "posicionar":  {"params": ["time", "robo", "num", "num"], "opcionais": [],
                    "desc": "teleporta para (x, y); x negativo = proprio campo"},
    "correr":      {"params": ["time", "robo"], "opcionais": ["num"],
                    "desc": "corre para frente sem parar [potencia]"},
    "girar":       {"params": ["time", "robo", "num"], "opcionais": [],
                    "desc": "gira o corpo em graus"},
    "chutar":      {"params": ["time", "robo", "num"], "opcionais": ["num"],
                    "desc": "chuta com potencia [direcao]"},
    "parar":       {"params": ["time", "robo"], "opcionais": [],
                    "desc": "para o comportamento atual"},
    "seguir_bola": {"params": ["time", "robo"], "opcionais": [],
                    "desc": "persegue a bola sem parar"},
    "atacar":      {"params": ["time", "robo"], "opcionais": [],
                    "desc": "persegue a bola e chuta para o gol adversario"},
    "defender":    {"params": ["time", "robo"], "opcionais": [],
                    "desc": "goleiro: protege o gol e agarra a bola"},
    "jogar":       {"params": ["time", "robo"], "opcionais": [],
                    "desc": "joga em time: passa, dribla, chuta e guarda a posicao"},
    "ir_para":     {"params": ["time", "robo", "num", "num"], "opcionais": [],
                    "desc": "corre ate (x, y) e fica la olhando a bola"},
    "marcar":      {"params": ["time", "robo", "robo"], "opcionais": [],
                    "desc": "marca o adversario de camisa N"},
    "esperar":     {"params": ["num"], "opcionais": [],
                    "desc": "espera N ciclos (1 ciclo = 0,1 s)"},
    "aguardar_inicio": {"params": [], "opcionais": [],
                    "desc": "espera alguem clicar em Kick Off no monitor"},
}

# Limites dos valores (tirados do manual / server.conf).
# Formato: comando -> [(posicao do argumento, minimo, maximo, nome), ...]
LIMITES = {
    "correr": [(2, -100, 100, "potencia")],
    "girar": [(2, -180, 180, "angulo")],
    "chutar": [(2, 0, 100, "potencia"), (3, -180, 180, "direcao")],
    "posicionar": [(2, -52.5, 52.5, "x"), (3, -34, 34, "y")],
    "ir_para": [(2, -52.5, 52.5, "x"), (3, -34, 34, "y")],
    "esperar": [(0, 1, 100000, "ciclos")],
}


def analisar(programa):
    conectados = {}     # tabela de simbolos: (time, numero) -> "jogador" ou "goleiro"
    _verificar_bloco(programa.comandos, conectados)
    return programa


def _verificar_bloco(comandos, conectados):
    for cmd in comandos:
        if isinstance(cmd, Repetir):
            if not isinstance(cmd.vezes, int) or cmd.vezes < 1:
                _erro("'repetir' precisa de um numero inteiro maior que zero", cmd)
            _verificar_bloco(cmd.corpo, conectados)     # verifica o corpo do laco
        else:
            _verificar_chamada(cmd, conectados)


def _verificar_chamada(cmd, conectados):
    # 1. o comando existe?
    if cmd.nome not in COMANDOS:
        _erro(f"comando desconhecido '{cmd.nome}'. Comandos validos: {', '.join(COMANDOS)}", cmd)

    # 2. quantidade de argumentos
    sig = COMANDOS[cmd.nome]
    tipos = sig["params"] + sig["opcionais"]
    minimo, maximo = len(sig["params"]), len(tipos)
    if not minimo <= len(cmd.args) <= maximo:
        esperado = str(minimo) if minimo == maximo else f"{minimo} a {maximo}"
        _erro(f"'{cmd.nome}' espera {esperado} argumentos, recebeu {len(cmd.args)}", cmd)

    # 3. tipo de cada argumento
    for i, (tipo, valor) in enumerate(zip(tipos, cmd.args)):
        if tipo == "time" and not isinstance(valor, str):
            _erro(f"argumento {i + 1} de '{cmd.nome}' deve ser o nome do time", cmd)
        if tipo == "robo" and not (isinstance(valor, int) and 1 <= valor <= 11):
            _erro(f"argumento {i + 1} de '{cmd.nome}': numero do robo deve ser inteiro "
                  f"de 1 a 11, recebeu {valor!r}", cmd)
        if tipo == "num" and not isinstance(valor, (int, float)):
            _erro(f"argumento {i + 1} de '{cmd.nome}' deve ser um numero, recebeu '{valor}'", cmd)

    # 4. valores dentro dos limites
    for indice, minimo_v, maximo_v, nome in LIMITES.get(cmd.nome, []):
        if indice < len(cmd.args) and not minimo_v <= cmd.args[indice] <= maximo_v:
            _erro(f"{nome} de '{cmd.nome}' deve estar entre {minimo_v} e {maximo_v}, "
                  f"recebeu {cmd.args[indice]}", cmd)

    # 5. regras que usam a tabela de simbolos (so para comandos que falam de um robo)
    if "time" not in tipos:
        return
    robo = (cmd.args[0], cmd.args[1])
    time_, numero = robo

    if cmd.nome in ("conectar", "goleiro"):
        if robo in conectados:
            _erro(f"robo {numero} do time '{time_}' ja foi conectado", cmd)
        times = {t for t, _ in conectados} | {time_}
        if len(times) > 2:
            _erro("o jogo so aceita 2 times", cmd)
        if cmd.nome == "goleiro" and any(t == time_ and tipo == "goleiro"   
                                         for (t, _), tipo in conectados.items()):
            _erro(f"o time '{time_}' ja tem um goleiro", cmd)
        conectados[robo] = "goleiro" if cmd.nome == "goleiro" else "jogador"
        return

    if robo not in conectados:
        _erro(f"robo {numero} do time '{time_}' usado antes de 'conectar({time_}, {numero})'", cmd)

    if cmd.nome == "defender" and conectados[robo] != "goleiro":
        _erro(f"so goleiro pode defender: conecte com 'goleiro({time_}, {numero})' "
              f"em vez de 'conectar'", cmd)


def _erro(msg, cmd):
    raise ErroCompilacao("semantico", msg, cmd.linha, cmd.coluna)
