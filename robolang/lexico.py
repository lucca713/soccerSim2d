"""Fase 1 - Analise lexica (o "lexer" ou "scanner").

Le o texto do programa caractere por caractere e agrupa os caracteres em
TOKENS (as "palavras" da linguagem). Espacos e comentarios sao jogados fora.

Exemplo:
    texto:   correr(amarelo, 1)
    tokens:  ID('correr')  ABRE_PAR  ID('amarelo')  VIRGULA  NUM(1)  FECHA_PAR  FIM

Tokens da linguagem:
    ID       nomes:   correr, amarelo, seguir_bola     ->  [a-zA-Z_][a-zA-Z0-9_]*
    NUM      numeros: 1, -10, 2.5                      ->  -?[0-9]+(\\.[0-9]+)?
    REPETIR  palavra reservada 'repetir'
    ( ) { } , ;
Comentarios comecam com '#' ou '//' e vao ate o fim da linha.

Cada token guarda a linha e a coluna onde comecou, para as mensagens de erro
conseguirem apontar o lugar exato do problema.
"""

from dataclasses import dataclass


class ErroCompilacao(Exception):
    """Erro de qualquer fase do compilador (lexico, sintatico ou semantico)."""

    def __init__(self, fase, msg, linha=None, coluna=None):
        self.fase, self.msg, self.linha, self.coluna = fase, msg, linha, coluna
        onde = f" (linha {linha}, coluna {coluna})" if linha else ""
        super().__init__(f"Erro {fase}{onde}: {msg}")


@dataclass
class Token:
    tipo: str       # ex: "ID", "NUM", "ABRE_PAR"
    valor: object   # ex: "correr", 10, "("
    linha: int
    coluna: int

    def __repr__(self):
        return f"{self.tipo}({self.valor!r}) @{self.linha}:{self.coluna}"


# Palavras que parecem ID mas tem significado especial.
PALAVRAS_RESERVADAS = {"repetir": "REPETIR"} #adicionar mais depois

# Simbolos de um caractere so.
SIMBOLOS = {"(": "ABRE_PAR", ")": "FECHA_PAR", "{": "ABRE_CHAVE",
            "}": "FECHA_CHAVE", ",": "VIRGULA", ";": "PONTO_VIRGULA"}


def analisar(fonte):
    """Recebe o texto do programa e devolve a lista de tokens."""
    tokens = []
    i = 0               # posicao atual no texto
    linha = 1           # linha atual (para mensagens de erro)
    inicio_linha = 0    # posicao onde a linha atual comeca (para calcular a coluna)
    n = len(fonte)

    while i < n:
        c = fonte[i]
        col = i - inicio_linha + 1

        # --- quebra de linha: so conta a linha
        if c == "\n":
            linha += 1
            i += 1
            inicio_linha = i

        # --- espacos: ignora
        elif c in " \t\r":
            i += 1

        # --- comentario: pula ate o fim da linha
        elif c == "#" or fonte.startswith("//", i):
            while i < n and fonte[i] != "\n":
                i += 1

        # --- simbolos: ( ) { } , ;
        elif c in SIMBOLOS:
            tokens.append(Token(SIMBOLOS[c], c, linha, col))
            i += 1

        # --- numero: comeca com digito, ou com '-' seguido de digito
        elif c.isdigit() or (c == "-" and i + 1 < n and fonte[i + 1].isdigit()):
            j = i + 1
            while j < n and (fonte[j].isdigit() or fonte[j] == "."):
                j += 1
            texto = fonte[i:j]
            try:
                valor = float(texto) if "." in texto else int(texto)
            except ValueError:      # ex: 1.2.3
                raise ErroCompilacao("lexico", f"numero invalido '{texto}'", linha, col)
            tokens.append(Token("NUM", valor, linha, col))
            i = j

        # --- nome (ID) ou palavra reservada: comeca com letra ou _
        elif c.isalpha() or c == "_":
            j = i + 1
            while j < n and (fonte[j].isalnum() or fonte[j] == "_"):
                j += 1
            palavra = fonte[i:j]
            tipo = PALAVRAS_RESERVADAS.get(palavra, "ID")
            tokens.append(Token(tipo, palavra, linha, col))
            i = j

        # --- qualquer outra coisa nao faz parte da linguagem
        else:
            raise ErroCompilacao("lexico", f"caractere inesperado '{c}'", linha, col)

    # token especial que marca o fim do programa (facilita o parser)
    tokens.append(Token("FIM", None, linha, i - inicio_linha + 1))
    return tokens
