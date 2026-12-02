"""Fase 5 - Execucao.

Le o codigo intermediario (gerado pelo gerador.py) e conversa com o
rcssserver por UDP.

COMO FUNCIONA A CONVERSA COM O SERVIDOR (capitulo 4.2 do manual)
-----------------------------------------------------------------
- Cada robo e um "cliente" separado: tem o seu proprio socket UDP.
- Para entrar no jogo, o robo manda "(init NomeDoTime (version 15))" para a
  porta 6000. O servidor responde "(init l 1 before_kick_off)":
      l               -> lado do campo (l = esquerdo, r = direito)
      1               -> numero da camisa que o servidor deu para ele
      before_kick_off -> modo de jogo atual
  IMPORTANTE: a resposta vem de OUTRA porta. Todos os comandos seguintes
  precisam ir para essa porta nova, nao para a 6000.
- Depois disso o servidor manda, sozinho, varias mensagens por segundo:
      (sense_body ...)  como o corpo esta: chega no COMECO de todo ciclo
      (see ...)         o que o robo esta vendo (a cada 150 ms)
      (hear ...)        o que ele ouviu (inclusive o juiz: "goal_l_1", ...)
- O jogo anda em CICLOS de 100 ms. Em cada ciclo o robo pode mandar UM
  comando principal: (dash ...), (turn ...), (kick ...), (catch ...), (move ...)
  e, junto com ele, um (turn_neck ...) para mexer a cabeca.

O CAMINHO DE CADA MENSAGEM QUE CHEGA
------------------------------------
    texto do servidor --protocolo.py--> arvore --mensagens.py--> objeto --mundo.py--> o que o robo sabe

O QUE O EXECUTOR FAZ
--------------------
1. Percorre as instrucoes do codigo intermediario uma por uma (como uma CPU).
2. A cada ciclo do servidor (funcao ciclo()):
     a) espera o (sense_body) de cada robo: e o sinal de que comecou um ciclo novo;
     b) le as mensagens e atualiza o mundo do robo;
     c) decide o comando do robo neste ciclo:
          - se tem um comando na fila (ex: girar, chutar), manda ele;
          - senao, roda o comportamento atual (comportamentos.py);
     d) manda tambem o comando do pescoco (habilidades.olhar).
"""

import select
import socket
import time
from collections import deque

import comportamentos
import habilidades
import mensagens
import protocolo
from mundo import Mundo

CICLO = 0.1     # segundos por ciclo do servidor (100 ms)

# Comportamentos que tambem rodam ANTES do Kick Off (eles sabem se
# posicionar sozinhos). Os outros so comecam quando o jogo comeca.
AGEM_ANTES_DO_JOGO = {"jogar"}


class ErroExecucao(Exception):
    pass


class Robo:
    """Um robo conectado: rede + mundo + o que ele esta fazendo."""

    def __init__(self, time_, numero, goleiro):
        self.time = time_
        self.numero = numero            # numero na RoboLang
        self.goleiro = goleiro
        self.mundo = Mundo(time_, goleiro)

        # rede
        self.sock = None                # socket UDP so deste robo
        self.endereco = None            # (ip, porta) para onde mandar os comandos

        # o que o robo vai fazer
        self.fila = deque()             # comandos de uma vez so (girar, chutar, posicionar)
        self.comportamento = None       # nome do comportamento repetido a cada ciclo
        self.args = []                  # argumentos do comportamento (ex: x, y do ir_para)
        self.base = None                # posicao base (o ultimo posicionar), usada pelo jogar
        self.estado = {}                # memoria do comportamento (ex: quando agarrou a bola)
        self.acao = ""                  # o que o comportamento esta fazendo agora (para o --ver)
        self.ciclos = 0                 # quantos ciclos este robo ja jogou
        self.eco = None                 # funcao que mostra o que e enviado (opcao --protocolo)

    @property
    def nome(self):
        return f"{self.time} {self.numero}"

    def enviar(self, comando):
        """Manda um comando do protocolo. O servidor exige o \\0 no final.
        O mundo tambem fica sabendo, para prever o efeito do comando."""
        self.sock.sendto((comando + "\0").encode(), self.endereco)
        self.mundo.registrar_comando(comando)
        if self.eco:
            self.eco(f"-> [{self.nome}] {comando}")


class Executor:
    def __init__(self, host="127.0.0.1", porta=6000, detalhado=False, ver=False, protocolo=False,
                 traducao=False):
        self.host = host
        self.porta = porta
        self.detalhado = detalhado      # --detalhado: mostra todo comando enviado
        self.ver = ver                  # --ver: mostra o que cada robo sabe, 1 vez por segundo
        self.protocolo = protocolo      # --protocolo: mostra TODA mensagem enviada e recebida
        self.traducao = traducao        # --traducao: mostra o que foi tirado de cada mensagem
        self.robos = {}                 # (time, numero) -> Robo
        self.modo = "before_kick_off"   # modo de jogo, informado pelo juiz
        self.ultimo_resumo = 0.0
        self.ja_ouvido = set()          # (ciclo, mensagem) do juiz ja mostradas

    def log(self, msg):
        print(f"  {msg}", flush=True)

    # =========================================================== programa
    def executar(self, codigo):
        """Interpreta o codigo intermediario. 'pc' (program counter) diz
        qual instrucao executar; lacos funcionam mudando o pc (DEC_PULA)."""
        rotulos = {instr[1]: i for i, instr in enumerate(codigo) if instr[0] == "ROTULO"}
        contadores = {}
        pc = 0
        try:
            while pc < len(codigo):
                op, *args = codigo[pc]
                pc += 1
                if op == "CONECTAR":
                    self.conectar(*args)
                elif op == "ENVIAR":
                    # comandos de uma vez so vao para a fila do robo; o ciclo() manda
                    robo = self.robos[(args[0], args[1])]
                    robo.fila.append(args[2])
                    if args[2].startswith("(move "):
                        x, y = args[2][6:-1].split()
                        robo.base = (float(x), float(y))   # o 'jogar' volta para ca
                    self.log(f"[{robo.nome}] {args[2]}")
                elif op == "COMPORTAMENTO":
                    robo = self.robos[(args[0], args[1])]
                    robo.comportamento, robo.args = args[2], list(args[3:])
                    robo.estado = {}
                    extra = f" {robo.args}" if robo.args else ""
                    self.log(f"[{robo.nome}] comportamento: {args[2]}{extra}")
                elif op == "ESPERAR":
                    for _ in range(int(args[0])):
                        self.ciclo()
                elif op == "AGUARDAR_INICIO":
                    self.aguardar_inicio()
                elif op == "CONTADOR":
                    contadores[args[0]] = args[1]
                elif op == "DEC_PULA":
                    contadores[args[0]] -= 1
                    if contadores[args[0]] > 0:
                        pc = rotulos[args[1]]

            # acabaram as instrucoes: termina de mandar o que sobrou nas filas
            while any(r.fila for r in self.robos.values()):
                self.ciclo()

            # se algum robo tem comportamento, continua rodando ate Ctrl+C
            ativos = [r for r in self.robos.values() if r.comportamento not in (None, "parar")]
            if ativos:
                print("\nPrograma terminou; comportamentos continuam rodando. Ctrl+C para sair.")
                while True:
                    self.ciclo()
        except KeyboardInterrupt:
            print("\nInterrompido.")
        finally:
            self.desconectar()

    def aguardar_inicio(self):
        # manda o que ja esta na fila (ex: posicionar) antes de esperar
        while any(r.fila for r in self.robos.values()):
            self.ciclo()
        if self.modo == "before_kick_off":
            print("\n>>> Clique em Referee -> Kick Off no monitor para comecar <<<\n", flush=True)
        while self.modo == "before_kick_off":
            self.ciclo()

    # =========================================================== rede
    def conectar(self, time_, numero, tipo):
        robo = Robo(time_, numero, goleiro=(tipo == "goleiro"))
        robo.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        robo.sock.settimeout(3)

        goalie = " (goalie)" if robo.goleiro else ""
        init = f"(init {time_} (version 15){goalie})"
        robo.sock.sendto((init + "\0").encode(), (self.host, self.porta))
        if self.protocolo:
            robo.eco = self.log
            self.log(f"-> [{robo.nome}] {init}")

        # espera a resposta (init l 1 before_kick_off)
        try:
            while True:
                dados, endereco = robo.sock.recvfrom(16384)
                msg = self.traduzir(dados, robo)
                if isinstance(msg, mensagens.Erro):
                    raise ErroExecucao(f"servidor recusou {robo.nome}: {msg.texto}")
                if isinstance(msg, mensagens.Init):
                    break
        except socket.timeout:
            raise ErroExecucao(f"o servidor nao respondeu em {self.host}:{self.porta}. "
                               "Ele esta rodando? (abra com: rcsoccersim)")

        robo.endereco = endereco    # a porta nova que o servidor criou para este robo
        robo.mundo.atualizar(msg)
        self.modo = msg.modo
        robo.sock.setblocking(False)  # daqui pra frente, ler sem travar o programa
        self.robos[(time_, numero)] = robo

        m = robo.mundo
        extra = f", camisa {m.numero} no servidor" if m.numero != numero else ""
        lado = "esquerdo" if m.lado == "l" else "direito"
        self.log(f"[{robo.nome}] {init} -> conectado no lado {lado}{extra}")

    def desconectar(self):
        if self.ver and self.robos:
            # quantos ciclos cada robo conseguiu jogar (se o PC estiver lento, perde ciclos)
            tempo = max(r.mundo.tempo for r in self.robos.values())
            agiram = min(r.ciclos for r in self.robos.values())
            print(f"\nO jogo chegou no ciclo {tempo}; o robo mais lento agiu em {agiram} ciclos.")
        for robo in self.robos.values():
            try:
                robo.enviar("(bye)")
                robo.sock.close()
            except OSError:
                pass

    def traduzir(self, dados, robo):
        """bytes do servidor -> objeto do mensagens.py (ou None se veio quebrado)."""
        texto = dados.decode(errors="replace")
        try:
            msg = mensagens.interpretar(protocolo.analisar(texto))
        except protocolo.ErroProtocolo as e:
            self.log(f"[{robo.nome}] mensagem ignorada: {e}")
            return None
        if self.protocolo:
            # <- = chegou do servidor. Mostra em que objeto o parser transformou
            # a mensagem e o comeco do texto original (as mensagens sao longas)
            texto = texto.rstrip("\0")
            if len(texto) > 150:
                texto = texto[:150] + " ..."
            self.log(f"<- [{robo.nome}] {type(msg).__name__:<12} {texto}")
        if self.traducao:
            # o que o parser + mensagens.py tiraram da mensagem
            seta = "   = " if self.protocolo else "<- "
            self.log(f"{seta}[{robo.nome}] {type(msg).__name__:<12} {mensagens.resumo(msg)}")
        return msg

    def receber(self, robo):
        """Le todas as mensagens que chegaram para o robo e atualiza o mundo dele.
        Devolve True se chegou um sense_body (= comecou um ciclo novo)."""
        ciclo_novo = False
        while True:
            try:
                dados = robo.sock.recv(16384)
            except (BlockingIOError, socket.timeout):
                return ciclo_novo
            msg = self.traduzir(dados, robo)
            if msg is None:
                continue
            robo.mundo.atualizar(msg)

            if isinstance(msg, mensagens.Corpo):
                ciclo_novo = True
            elif isinstance(msg, mensagens.Audicao) and msg.origem == "juiz":
                self.ouvir_juiz(msg.tempo, msg.texto)
            elif isinstance(msg, (mensagens.Erro, mensagens.Aviso)):
                self.log(f"[{robo.nome}] servidor: {msg.texto}")

    def ouvir_juiz(self, tempo, texto):
        """Mostra o que o juiz disse uma vez so, mesmo que 22 robos ouçam."""
        if (tempo, texto) in self.ja_ouvido:
            return
        self.ja_ouvido.add((tempo, texto))
        if texto.startswith(("yellow_card", "red_card")):
            self.log(f"juiz (ciclo {tempo}): cartao {texto}")
            return
        self.modo = texto
        if texto.startswith("goal_") and texto[-1].isdigit():
            self.log(f"juiz (ciclo {tempo}): GOL! {self.placar()}")
        else:
            self.log(f"juiz (ciclo {tempo}): {texto}")

    def placar(self):
        """Ex: 'amarelo 1 x azul 0'. Usa o maior placar que algum robo ja
        ouviu de cada lado (nem todos ouvem o juiz no mesmo instante)."""
        nomes = {"l": "esquerdo", "r": "direito"}
        gols = {"l": 0, "r": 0}
        for r in self.robos.values():
            m = r.mundo
            if m.lado is None:
                continue
            outro = "r" if m.lado == "l" else "l"
            nomes[m.lado] = r.time
            gols[m.lado] = max(gols[m.lado], m.placar["nos"])
            gols[outro] = max(gols[outro], m.placar["eles"])
        return f"{nomes['l']} {gols['l']} x {nomes['r']} {gols['r']}"

    # =========================================================== ciclo
    def ciclo(self):
        """Um ciclo do jogo: espera cada robo receber o sense_body (o servidor
        manda no comeco de todo ciclo) e entao decide o comando dele.
        Se o servidor nao mandar nada em 150 ms, segue em frente."""
        faltam = set(self.robos.values())
        limite = time.monotonic() + 0.15
        while faltam:
            restante = limite - time.monotonic()
            if restante <= 0:
                break
            prontos, _, _ = select.select([r.sock for r in self.robos.values()], [], [], restante)
            for robo in self.robos.values():
                if robo.sock in prontos and self.receber(robo):
                    self.agir(robo)
                    faltam.discard(robo)
        if not self.robos:
            time.sleep(CICLO)
        self.mostrar_mundo()

    def agir(self, robo):
        """Escolhe e manda o comando deste robo neste ciclo."""
        robo.ciclos += 1
        m = robo.mundo
        if robo.fila:
            comando = robo.fila.popleft()
            if comando.startswith("(turn "):
                comando = self.girar_completo(robo, float(comando[6:-1]))
            self.mandar(robo, comando)
            return

        nome = robo.comportamento
        if nome in (None, "parar"):
            return
        if m.modo == "before_kick_off" and nome not in AGEM_ANTES_DO_JOGO:
            return      # antes do Kick Off o relogio esta parado: espera

        comando = comportamentos.COMPORTAMENTOS[nome](robo)
        if comando:
            self.mandar(robo, comando)
        pescoco = habilidades.olhar(m, robo.ciclos)
        if pescoco:
            robo.enviar(pescoco)

    def girar_completo(self, robo, angulo):
        """Usado pelo comando girar(): se o robo esta correndo, o servidor gira
        menos que o pedido. O que faltar volta para a fila e gira no proximo ciclo."""
        m = robo.mundo
        fator = 1 + m.inercia * m.velocidade
        momento = max(-180, min(180, angulo * fator))
        falta = angulo - momento / fator
        if abs(falta) > 1:
            robo.fila.appendleft(f"(turn {falta:.0f})")
        return f"(turn {momento:.0f})"

    # =========================================================== util
    def mandar(self, robo, comando):
        robo.enviar(comando)
        if self.detalhado:
            # mostra o comando e, quando muda, o motivo (robo.acao)
            motivo = ""
            if robo.acao and robo.acao != robo.estado.get("_acao_mostrada"):
                robo.estado["_acao_mostrada"] = robo.acao
                motivo = f"   <- {robo.acao}"
            self.log(f"[{robo.nome}] {comando}{motivo}")

    def mostrar_mundo(self):
        """Opcao --ver: uma vez por segundo, mostra o que cada robo sabe."""
        if not self.ver or time.monotonic() - self.ultimo_resumo < 1.0:
            return
        self.ultimo_resumo = time.monotonic()
        print(f"--- ciclo {max((r.mundo.tempo for r in self.robos.values()), default=0)}"
              f" | {self.modo} | {self.placar()}", flush=True)
        for robo in self.robos.values():
            print(f"  [{robo.nome:>10}] {robo.comportamento or '-':<11} {robo.mundo.resumo()}",
                  flush=True)
            if robo.acao:
                print(f"  {'':>12} -> {robo.acao}", flush=True)
