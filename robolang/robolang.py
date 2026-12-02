#!/usr/bin/env python3
"""RoboLang - compilador de uma linguagem para controlar robos no rcssserver.

Uso:
    python3 robolang.py programa.rob             compila e executa
    python3 robolang.py programa.rob --fases     mostra tokens, AST e codigo gerado
    python3 robolang.py programa.rob --compilar  so compila (nao conecta no servidor)
    python3 robolang.py programa.rob --ver       mostra o que cada robo sabe (1 vez por segundo)
    python3 robolang.py programa.rob --protocolo mostra TODA mensagem trocada com o servidor
    python3 robolang.py programa.rob --traducao  mostra o que foi tirado de cada mensagem
    python3 robolang.py --comandos               lista os comandos da linguagem
"""

import argparse
import pprint
import signal
import sys

import executor
import gerador
import lexico
import semantico
import sintatico


def compilar(fonte, mostrar_fases=False):
    tokens = lexico.analisar(fonte)
    if mostrar_fases:
        _titulo("1. TOKENS (analise lexica)")
        for t in tokens:
            print(f"  {t}")

    ast = sintatico.analisar(tokens)
    if mostrar_fases:
        _titulo("2. AST (analise sintatica)")
        pprint.pprint(ast.comandos, width=100)

    semantico.analisar(ast)
    if mostrar_fases:
        _titulo("3. ANALISE SEMANTICA")
        print("  OK - nenhum erro encontrado")

    codigo = gerador.gerar(ast)
    if mostrar_fases:
        _titulo("4. CODIGO GERADO")
        print(gerador.listar(codigo))
    return codigo


def _titulo(texto):
    print(f"\n=== {texto} ===")


def _mostrar_erro(erro, fonte, arquivo):
    print(f"{arquivo}: {erro}", file=sys.stderr)
    if erro.linha:
        linha = fonte.splitlines()[erro.linha - 1] if erro.linha <= len(fonte.splitlines()) else ""
        print(f"    {linha}", file=sys.stderr)
        print(f"    {' ' * (erro.coluna - 1)}^", file=sys.stderr)


def _listar_comandos():
    print("Comandos da RoboLang:\n")
    for nome, sig in semantico.COMANDOS.items():
        params = sig["params"] + [f"[{p}]" for p in sig["opcionais"]]
        print(f"  {nome}({', '.join(params)})".ljust(42) + sig["desc"])
    print("\n  repetir N { ... }".ljust(43) + "repete os comandos N vezes")


def _parar(*_):
    """Fechar o terminal ou 'kill' (SIGTERM) desconecta os robos direitinho,
    igual ao Ctrl+C."""
    raise KeyboardInterrupt


def main():
    signal.signal(signal.SIGTERM, _parar)
    ap = argparse.ArgumentParser(description="Compilador RoboLang para o rcssserver")
    ap.add_argument("arquivo", nargs="?", help="programa .rob")
    ap.add_argument("--fases", action="store_true", help="mostra cada fase da compilacao")
    ap.add_argument("--compilar", action="store_true", help="so compila, nao executa")
    ap.add_argument("--detalhado", action="store_true", help="mostra todo comando enviado")
    ap.add_argument("--ver", action="store_true", help="mostra o que cada robo sabe, 1 vez por segundo")
    ap.add_argument("--protocolo", action="store_true",
                    help="mostra toda mensagem enviada (->) e recebida (<-) do servidor")
    ap.add_argument("--traducao", action="store_true",
                    help="mostra as partes importantes que o parser tirou de cada mensagem")
    ap.add_argument("--comandos", action="store_true", help="lista os comandos da linguagem")
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--porta", type=int, default=6000)
    args = ap.parse_args()

    if args.comandos:
        _listar_comandos()
        return 0
    if not args.arquivo:
        ap.print_help()
        return 1

    with open(args.arquivo, encoding="utf-8") as f:
        fonte = f.read()

    try:
        codigo = compilar(fonte, args.fases)
    except lexico.ErroCompilacao as e:
        _mostrar_erro(e, fonte, args.arquivo)
        return 1

    if args.compilar:
        print("\nCompilado com sucesso.")
        return 0

    print("\nExecutando...")
    try:
        executor.Executor(args.host, args.porta, args.detalhado, args.ver, args.protocolo,
                          args.traducao).executar(codigo)
    except executor.ErroExecucao as e:
        print(f"Erro de execucao: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
