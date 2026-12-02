"""Fase 4 - Geracao de codigo intermediario.

Traduz a AST (arvore) para uma LISTA de instrucoes simples, parecida com
assembly. Cada instrucao e uma tupla: (OPERACAO, argumento1, argumento2, ...).

Exemplo:
    programa:   conectar(amarelo, 1)
                chutar(amarelo, 1, 80)

    codigo:     ("CONECTAR", "amarelo", 1, "jogador")
                ("ENVIAR",   "amarelo", 1, "(kick 80 0)")

As instrucoes ENVIAR ja carregam o comando do protocolo do servidor
(capitulo 4.2 do manual): (dash 100), (turn 30), (kick 80 0), (move -10 0).

Instrucoes que existem:
    CONECTAR      time robo tipo       -> (init time (version 15) [(goalie)])
    ENVIAR        time robo comando    -> manda um comando do protocolo, uma vez
    COMPORTAMENTO time robo nome [args] -> comportamento repetido a cada ciclo
                                        (a logica fica em comportamentos.py)
    ESPERAR       n                    -> deixa passar n ciclos
    AGUARDAR_INICIO                    -> espera o Kick Off
    CONTADOR      id n                 -> cria um contador de laco com valor n
    ROTULO        nome                 -> marca um ponto do programa (destino de pulo)
    DEC_PULA      id rotulo            -> id = id - 1; se id > 0, pula para rotulo

Como o 'repetir' vira codigo (igual um laco em assembly):

    repetir 3 {             CONTADOR  c0 3
        girar(a, 1, 90)     L0:
    }                       ENVIAR    a 1 (turn 90)
                            DEC_PULA  c0 L0
"""

from sintatico import Repetir


def _num(v):
    """Escreve o numero sem casas decimais inuteis: 10.0 -> '10', 2.5 -> '2.5'."""
    return f"{v:g}" if isinstance(v, float) else str(v)


class Gerador:
    def __init__(self):
        self.codigo = []    # lista de instrucoes geradas
        self.lacos = 0      # quantos lacos ja criamos (para dar nomes unicos c0, c1...)

    def emitir(self, *instr):
        self.codigo.append(instr)

    def gerar(self, programa):
        self.bloco(programa.comandos)
        return self.codigo

    def bloco(self, comandos):
        for cmd in comandos:
            if isinstance(cmd, Repetir):
                self.repetir(cmd)
            else:
                self.chamada(cmd)

    def repetir(self, cmd):
        id_laco = f"c{self.lacos}"
        rotulo = f"L{self.lacos}"
        self.lacos += 1
        self.emitir("CONTADOR", id_laco, cmd.vezes)
        self.emitir("ROTULO", rotulo)
        self.bloco(cmd.corpo)                    # gera o corpo do laco (pode ter outro repetir dentro)
        self.emitir("DEC_PULA", id_laco, rotulo)

    def chamada(self, cmd):
        """Traduz um comando da linguagem para instrucoes."""
        a = cmd.args
        n = cmd.nome

        # --- conexao
        if n == "conectar":
            self.emitir("CONECTAR", a[0], a[1], "jogador")
        elif n == "goleiro":
            self.emitir("CONECTAR", a[0], a[1], "goleiro")

        # --- comandos de uma vez so: viram direto um comando do protocolo
        elif n == "posicionar":
            self.emitir("ENVIAR", a[0], a[1], f"(move {_num(a[2])} {_num(a[3])})")
        elif n == "girar":
            self.emitir("ENVIAR", a[0], a[1], f"(turn {_num(a[2])})")
        elif n == "chutar":
            direcao = a[3] if len(a) > 3 else 0      # parametro opcional
            self.emitir("ENVIAR", a[0], a[1], f"(kick {_num(a[2])} {_num(direcao)})")

        # --- comportamentos: o executor decide o comando a cada ciclo
        elif n == "correr":
            potencia = a[2] if len(a) > 2 else 100   # parametro opcional
            self.emitir("COMPORTAMENTO", a[0], a[1], "correr", potencia)
        elif n in ("parar", "seguir_bola", "atacar", "defender", "jogar"):
            self.emitir("COMPORTAMENTO", a[0], a[1], n)
        elif n in ("ir_para", "marcar"):
            self.emitir("COMPORTAMENTO", a[0], a[1], n, *a[2:])   # leva os argumentos junto

        # --- controle de tempo
        elif n == "esperar":
            self.emitir("ESPERAR", a[0])
        elif n == "aguardar_inicio":
            self.emitir("AGUARDAR_INICIO")


def gerar(programa):
    return Gerador().gerar(programa)


def listar(codigo):
    """Mostra o codigo gerado de um jeito legivel (usado com --fases)."""
    linhas = []
    for i, instr in enumerate(codigo):
        op, *args = instr
        if op == "ROTULO":
            linhas.append(f"{args[0]}:")
            continue
        texto = " ".join(str(x) for x in args)
        linhas.append(f"  {i:03d}  {op:<15} {texto}")
    return "\n".join(linhas)
