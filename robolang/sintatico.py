"""Fase 2 - Analise sintatica (o "parser").

Recebe a lista de tokens e verifica se ela segue a GRAMATICA da linguagem.
Se seguir, monta a AST (arvore sintatica abstrata): uma estrutura que
representa o programa e e facil de percorrer nas proximas fases.

Gramatica (EBNF):

    programa  ::= { comando } FIM
    comando   ::= chamada [ ';' ]
                | 'repetir' NUM '{' { comando } '}'
    chamada   ::= ID '(' [ argumento { ',' argumento } ] ')'
    argumento ::= NUM | ID

    { x } = x pode repetir zero ou mais vezes
    [ x ] = x e opcional

Tecnica usada: PARSER DESCENDENTE RECURSIVO.
Cada regra da gramatica vira uma funcao com o mesmo nome (programa,
comando, repetir, chamada, argumento). Uma regra que usa outra chama a
funcao dela. Como 'comando' pode conter 'repetir', que contem 'comando',
as funcoes se chamam recursivamente -- por isso o nome.

Exemplo de AST:
    repetir 2 { girar(amarelo, 1, 90) }

    Repetir(vezes=2, corpo=[
        Chamada(nome='girar', args=['amarelo', 1, 90])
    ])
"""

from dataclasses import dataclass, field
from lexico import ErroCompilacao


# ---------------------------------------------------------------- nos da AST

@dataclass
class Chamada:          # ex: correr(amarelo, 1)
    nome: str
    args: list
    linha: int
    coluna: int


#adicionar mais palavras reservadas
@dataclass
class Repetir:          # ex: repetir 3 { ... }
    vezes: int
    corpo: list         # lista de Chamada / Repetir
    linha: int
    coluna: int


@dataclass
class Programa:
    comandos: list = field(default_factory=list)


# ---------------------------------------------------------------- parser

class Parser:
    def __init__(self, tokens):
        self.tokens = tokens
        self.pos = 0        # indice do token que estamos olhando

    @property
    def atual(self):
        return self.tokens[self.pos]

    def consumir(self, tipo, descricao):
        """Exige que o token atual seja do 'tipo' esperado e avanca.
        Se nao for, e um erro de sintaxe."""
        tok = self.atual
        if tok.tipo != tipo:
            achou = "fim do arquivo" if tok.tipo == "FIM" else f"'{tok.valor}'"
            raise ErroCompilacao("sintatico", f"esperava {descricao}, encontrou {achou}",
                                 tok.linha, tok.coluna)
        self.pos += 1
        return tok

    # programa ::= { comando } FIM
    def programa(self):
        prog = Programa()
        while self.atual.tipo != "FIM":
            prog.comandos.append(self.comando())
        return prog

    # comando ::= chamada [ ';' ] | 'repetir' NUM '{' { comando } '}'
    def comando(self):
        # olhamos o token atual para decidir qual alternativa da regra seguir
        if self.atual.tipo == "REPETIR":
            return self.repetir()
        cmd = self.chamada()
        if self.atual.tipo == "PONTO_VIRGULA":     # ';' e opcional
            self.pos += 1
        return cmd

    def repetir(self):
        inicio = self.consumir("REPETIR", "'repetir'")
        vezes = self.consumir("NUM", "numero de repeticoes")
        self.consumir("ABRE_CHAVE", "'{'")
        corpo = []
        while self.atual.tipo not in ("FECHA_CHAVE", "FIM"):
            corpo.append(self.comando())        # recursao: comando dentro de repetir
        self.consumir("FECHA_CHAVE", "'}'")
        return Repetir(vezes.valor, corpo, inicio.linha, inicio.coluna)

    # chamada ::= ID '(' [ argumento { ',' argumento } ] ')'
    def chamada(self):
        nome = self.consumir("ID", "nome de um comando")
        self.consumir("ABRE_PAR", "'(' depois do nome do comando")
        args = []
        if self.atual.tipo != "FECHA_PAR":      # tem pelo menos um argumento
            args.append(self.argumento())
            while self.atual.tipo == "VIRGULA":
                self.pos += 1
                args.append(self.argumento())
        self.consumir("FECHA_PAR", "')' ou ','")
        return Chamada(nome.valor, args, nome.linha, nome.coluna)

    # argumento ::= NUM | ID
    def argumento(self):
        tok = self.atual
        if tok.tipo in ("NUM", "ID"):
            self.pos += 1
            return tok.valor
        achou = "fim do arquivo" if tok.tipo == "FIM" else f"'{tok.valor}'"
        raise ErroCompilacao("sintatico", f"esperava um argumento (numero ou nome), encontrou {achou}",
                             tok.linha, tok.coluna)


def analisar(tokens):
    return Parser(tokens).programa()
