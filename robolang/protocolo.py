"""Parser do PROTOCOLO do servidor (as mensagens que o rcssserver manda).

A RoboLang tem um compilador que ESCREVE no protocolo do servidor. Este
arquivo faz o caminho contrario: LE o que o servidor responde. Sao as mesmas
fases de um compilador, so que para outra linguagem:

    "(see 12 ((b) 5.2 3) ((g r) 40 10))"
          |
          v   1. analise LEXICA      (funcao analisar_lexico)
    ABRE NOME(see) NUM(12) ABRE ABRE NOME(b) FECHA NUM(5.2) NUM(3) FECHA ...
          |
          v   2. analise SINTATICA   (classe Parser)
    ["see", 12, [["b"], 5.2, 3], [["g", "r"], 40, 10]]
          |
          v   3. interpretacao       (arquivo mensagens.py)
    Visao(tempo=12, bola=..., gols=...)

Por que nao usar so regex? As mensagens tem parenteses DENTRO de parenteses,
em qualquer profundidade:  (sense_body 0 (arm (movable 0) (target 0 0)))
Isso e uma linguagem livre de contexto: regex nao consegue garantir que os
parenteses fecham certo, mas uma gramatica consegue.

GRAMATICA (EBNF) das mensagens do servidor:

    mensagem ::= lista FIM
    lista    ::= '(' { elemento } ')'
    elemento ::= lista | NOME | NUM | TEXTO

    NOME  ::= qualquer sequencia sem espaco, '(' , ')' ou '"'   ex: see, goal_l_1
    NUM   ::= numero inteiro ou decimal (pode ter sinal e expoente) ex: -3, 0.5, 1e-05
    TEXTO ::= '"' ... '"'   (pode ter espacos dentro)             ex: "Amarelo"

Esse formato tem nome: S-EXPRESSION (expressao simbolica), o mesmo da
linguagem Lisp.

Teste rapido pelo terminal (mostra as 3 fases):
    python3 protocolo.py "(see 12 ((b) 5.2 3) ((p \\"Azul\\" 1 goalie) 20 -29))"
"""

import re
from dataclasses import dataclass


class ErroProtocolo(Exception):
    """Mensagem do servidor que nao segue a gramatica."""

    def __init__(self, msg, posicao, texto):
        self.posicao = posicao
        trecho = texto[max(0, posicao - 20):posicao + 20]
        super().__init__(f"{msg} (posicao {posicao}: ...{trecho}...)")


# =================================================================== 1. LEXICO

@dataclass
class Token:
    tipo: str       # "ABRE", "FECHA", "NOME", "NUM", "TEXTO" ou "FIM"
    valor: object   # o texto do nome, o numero, ...
    posicao: int    # em que caractere da mensagem ele comecou

    def __repr__(self):
        if self.tipo in ("ABRE", "FECHA", "FIM"):
            return self.tipo
        return f"{self.tipo}({self.valor!r})"


# Um NUM e um "pedaco" que inteiro tem cara de numero: -3  0.5  .5  1e-05
RE_NUMERO = re.compile(r"[-+]?(\d+\.?\d*|\.\d+)([eE][-+]?\d+)?")

# Caracteres que terminam um NOME ou NUM.
SEPARADORES = set(' \t\r\n()"')


def analisar_lexico(texto):
    """Fase 1: transforma o texto da mensagem em uma lista de tokens."""
    tokens = []
    i, n = 0, len(texto)

    while i < n:
        c = texto[i]

        if c in " \t\r\n":                  # espacos: ignora
            i += 1

        elif c == "(":
            tokens.append(Token("ABRE", c, i))
            i += 1

        elif c == ")":
            tokens.append(Token("FECHA", c, i))
            i += 1

        elif c == '"':                      # TEXTO: vai ate a proxima aspa
            fim = texto.find('"', i + 1)
            if fim == -1:
                raise ErroProtocolo("texto aberto com \" e nunca fechado", i, texto)
            tokens.append(Token("TEXTO", texto[i + 1:fim], i))
            i = fim + 1

        else:                               # NOME ou NUM: le ate um separador
            j = i
            while j < n and texto[j] not in SEPARADORES:
                j += 1
            pedaco = texto[i:j]
            if RE_NUMERO.fullmatch(pedaco):
                # "3" vira int 3; "3.5" ou "1e-05" vira float
                eh_inteiro = pedaco.lstrip("+-").isdigit()
                tokens.append(Token("NUM", int(pedaco) if eh_inteiro else float(pedaco), i))
            else:
                tokens.append(Token("NOME", pedaco, i))
            i = j

    tokens.append(Token("FIM", None, n))
    return tokens


# =================================================================== 2. SINTATICO

class Parser:
    """Fase 2: parser DESCENDENTE RECURSIVO, igual ao sintatico.py da RoboLang.
    Cada regra da gramatica vira um metodo: mensagem(), lista(), elemento().

    O resultado (a arvore) e feito de listas do Python:
        (see 12 ((b) 5.2 3))   ->   ["see", 12, [["b"], 5.2, 3]]
    """

    def __init__(self, tokens, texto):
        self.tokens = tokens
        self.texto = texto      # so para mostrar nas mensagens de erro
        self.pos = 0

    @property
    def atual(self):
        return self.tokens[self.pos]

    def erro(self, msg):
        raise ErroProtocolo(msg, self.atual.posicao, self.texto)

    # mensagem ::= lista FIM
    def mensagem(self):
        if self.atual.tipo != "ABRE":
            self.erro("a mensagem deveria comecar com '('")
        arvore = self.lista()
        if self.atual.tipo != "FIM":
            self.erro("sobrou texto depois do ')' final")
        return arvore

    # lista ::= '(' { elemento } ')'
    def lista(self):
        self.pos += 1                       # consome o '('
        itens = []
        while self.atual.tipo not in ("FECHA", "FIM"):
            itens.append(self.elemento())
        if self.atual.tipo == "FIM":
            self.erro("faltou fechar um ')'")
        self.pos += 1                       # consome o ')'
        return itens

    # elemento ::= lista | NOME | NUM | TEXTO
    def elemento(self):
        tok = self.atual
        if tok.tipo == "ABRE":
            return self.lista()             # recursao: lista dentro de lista
        self.pos += 1
        return tok.valor


def analisar(texto):
    """Le uma mensagem do servidor e devolve a arvore (listas do Python).

    Junta as fases 1 e 2. O servidor termina toda mensagem com o caractere
    \\0 (zero), entao tiramos ele antes.
    """
    texto = texto.rstrip("\0").strip()
    return Parser(analisar_lexico(texto), texto).mensagem()


# =================================================================== teste no terminal

if __name__ == "__main__":
    import pprint
    import sys

    import mensagens

    exemplo = sys.argv[1] if len(sys.argv) > 1 else \
        '(see 12 ((f c) 11.1 -27 0 0) ((b) 5.2 3 -0.4 1) ((p "Azul" 1 goalie) 20.1 -29 0 0 0 0) ((l r) 62.8 90))'
    print("MENSAGEM:\n ", exemplo)
    print("\n1. TOKENS:")
    print(" ", analisar_lexico(exemplo))
    print("\n2. ARVORE:")
    pprint.pprint(analisar(exemplo), indent=2, width=100)
    print("\n3. OBJETO (mensagens.py):")
    pprint.pprint(mensagens.interpretar(analisar(exemplo)), indent=2, width=100)
