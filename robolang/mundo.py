"""O MODELO DE MUNDO: tudo o que UM robo sabe sobre o jogo.

O servidor nunca conta para o robo "voce esta em (x, y)". Ele so manda o
que o robo VE: "a bandeira do centro esta a 11 m, 27 graus para a esquerda".
Este arquivo junta as mensagens (ja traduzidas pelo mensagens.py) e calcula:

    - onde EU estou (x, y) e para onde estou virado      -> localizacao
    - onde esta a BOLA e para onde ela esta indo          -> x, y, vx, vy
    - onde estao meus COLEGAS e os ADVERSARIOS            -> lista de Jogador
    - modo de jogo, placar, folego, regras do servidor    -> juiz e parametros

SISTEMA DE COORDENADAS (o mesmo do comando move)
------------------------------------------------
Cada time ve o campo como se ele sempre atacasse para a DIREITA:

         y = -34  (lado de cima no monitor, para o time esquerdo)
        +-------------------------------------------+
        |                     |                     |
  meu   |-52,5               0,0               52,5 |  gol
  gol   |                     |                     |  adversario
        |                     |                     |
        +-------------------------------------------+
         y = +34

    x negativo = meu campo, x positivo = campo do adversario
    angulo 0 = virado para o gol adversario; 90 = virado para y positivo

O time do lado direito (r) recebe as bandeiras com nomes do campo real
("f r t" = bandeira direita de cima), entao para ele trocamos o sinal das
posicoes das bandeiras. Assim o codigo dos comportamentos e o mesmo para os
dois lados.

COMO O ROBO DESCOBRE ONDE ESTA (localizacao por bandeiras)
----------------------------------------------------------
Sabemos a posicao REAL de cada bandeira no campo (tabela MARCOS abaixo).
Com DUAS bandeiras A e B vistas ao mesmo tempo:

    1. a seta de A para B no campo real tem um angulo (ex: 0 graus);
    2. a mesma seta, vista pelo robo, tem outro angulo (ex: -30 graus);
    3. a diferenca e para onde a cabeca do robo esta virada (30 graus);
    4. sabendo o angulo, "andamos para tras" a partir de A:
           minha posicao = A - (seta do robo ate A, girada pelo angulo)

Com mais bandeiras fazemos isso para varios pares e tiramos a MEDIA, dando
mais peso para as bandeiras mais perto (o servidor arredonda mais as
distancias longas).
"""

import math
import time
from dataclasses import dataclass

import mensagens

# =================================================================== campo

COMPRIMENTO = 105.0         # o campo vai de x = -52,5 ate 52,5
LARGURA = 68.0              # e de y = -34 ate 34
MEIO_X = COMPRIMENTO / 2
MEIO_Y = LARGURA / 2
AREA_X = MEIO_X - 16.5      # a grande area comeca 16,5 m antes do fundo (x = 36)
AREA_Y = 20.16              # e vai de y = -20,16 ate 20,16
MEU_GOL = (-MEIO_X, 0.0)
GOL_ADVERSARIO = (MEIO_X, 0.0)


def _criar_marcos():
    """Posicao real de cada bandeira e gol (no sistema do time ESQUERDO).
    Fonte: manual do rcssserver, figura das bandeiras do campo."""
    m = {
        "f c": (0, 0), "f c t": (0, -34), "f c b": (0, 34),
        "f l t": (-52.5, -34), "f l b": (-52.5, 34), "f r t": (52.5, -34), "f r b": (52.5, 34),
        "g l": (-52.5, 0), "g r": (52.5, 0),
        "f g l t": (-52.5, -7.01), "f g l b": (-52.5, 7.01),
        "f g r t": (52.5, -7.01), "f g r b": (52.5, 7.01),
        "f p l t": (-36, -20.16), "f p l c": (-36, 0), "f p l b": (-36, 20.16),
        "f p r t": (36, -20.16), "f p r c": (36, 0), "f p r b": (36, 20.16),
        # bandeiras 5 m fora do campo
        "f t 0": (0, -39), "f b 0": (0, 39), "f l 0": (-57.5, 0), "f r 0": (57.5, 0),
    }
    for d in (10, 20, 30, 40, 50):
        m[f"f t l {d}"], m[f"f t r {d}"] = (-d, -39), (d, -39)
        m[f"f b l {d}"], m[f"f b r {d}"] = (-d, 39), (d, 39)
    for d in (10, 20, 30):
        m[f"f l t {d}"], m[f"f l b {d}"] = (-57.5, -d), (-57.5, d)
        m[f"f r t {d}"], m[f"f r b {d}"] = (57.5, -d), (57.5, d)
    return {nome: (float(x), float(y)) for nome, (x, y) in m.items()}


MARCOS = _criar_marcos()

# Modos de jogo (o juiz manda pelo hear). O sufixo _l ou _r diz o lado.
#   kick_in_l = lateral para o time esquerdo
#   offside_l = o time esquerdo ficou impedido -> a bola e do time direito
MODOS_A_FAVOR = {"kick_off", "kick_in", "free_kick", "corner_kick", "goal_kick",
                 "indirect_free_kick", "goalie_catch_ball", "penalty_kick", "penalty_setup",
                 "penalty_ready", "penalty_taken"}
MODOS_CONTRA = {"offside", "foul_charge", "foul_push", "foul_multiple_attack", "foul_ballout",
                "back_pass", "free_kick_fault", "catch_fault", "illegal_defense",
                "penalty_miss", "penalty_score"}


# =================================================================== matematica

def normalizar(angulo):
    """Deixa o angulo entre -180 e 180 graus. Ex: 200 -> -160."""
    return (angulo + 180) % 360 - 180


def polar(distancia, angulo):
    """(distancia, angulo em graus) -> (x, y)."""
    r = math.radians(angulo)
    return distancia * math.cos(r), distancia * math.sin(r)


def angulo_de(dx, dy):
    """Angulo (graus) da seta (dx, dy)."""
    return math.degrees(math.atan2(dy, dx))


def distancia(a, b):
    return math.hypot(a[0] - b[0], a[1] - b[1])


def distancia_ponto_segmento(p, a, b):
    """Distancia do ponto p ate o segmento a-b (usado para ver se um
    adversario esta no caminho de um passe)."""
    ax, ay = b[0] - a[0], b[1] - a[1]
    tamanho2 = ax * ax + ay * ay
    if tamanho2 == 0:
        return distancia(p, a)
    t = max(0.0, min(1.0, ((p[0] - a[0]) * ax + (p[1] - a[1]) * ay) / tamanho2))
    return distancia(p, (a[0] + t * ax, a[1] + t * ay))


# =================================================================== objetos

@dataclass
class Bola:
    x: float
    y: float
    vx: float = 0.0             # quanto a bola anda por ciclo (m/ciclo)
    vy: float = 0.0
    instante: float = 0.0       # time.monotonic() de quando VIMOS a bola
    tempo: int = 0              # ciclo do servidor da posicao atual (vista ou prevista)
    distancia_vista: float = 99.0  # a que distancia estava quando vimos (perto = preciso)

    @property
    def posicao(self):
        return (self.x, self.y)

    @property
    def velocidade(self):
        return math.hypot(self.vx, self.vy)


@dataclass
class Jogador:
    x: float
    y: float
    lado: str                   # "colega", "adversario" ou "desconhecido"
    numero: int = None          # None se estava longe demais para ler a camisa
    goleiro: bool = False
    corpo: float = None         # para onde ele esta virado (graus, nosso sistema)
    instante: float = 0.0       # quando foi visto

    @property
    def posicao(self):
        return (self.x, self.y)


# =================================================================== mundo

class Mundo:
    def __init__(self, nome_time, goleiro=False):
        self.nome_time = nome_time
        self.sou_goleiro = goleiro

        # --- juiz e jogo
        self.lado = None            # "l" ou "r"
        self.numero = None          # minha camisa
        self.modo = "before_kick_off"
        self.tempo = 0              # ciclo do servidor (anda 10 por segundo depois do Kick Off)
        self.placar = {"nos": 0, "eles": 0}
        self.segurando = False      # goleiro: estou com a bola nas maos?
        # Regra: quem cobra uma bola parada (saida, falta, lateral...) nao
        # pode tocar na bola de novo antes de outro jogador. Guardamos o
        # ciclo da cobranca; None = posso tocar.
        self.cobrei_no_ciclo = None

        # --- regras do servidor (server_param / player_type)
        self.server = {}
        self.player = {}
        self.tipos = {}
        self.meu_tipo = 0

        # --- eu
        self.x = None               # None = ainda nao sei onde estou
        self.y = None
        self.corpo = 0.0            # para onde o corpo aponta (graus)
        self.angulo_cabeca = 0.0    # cabeca em relacao ao corpo (-90 a 90)
        self.instante_posicao = 0.0
        self.tempo_posicao = 0
        self.vx = self.vy = 0.0     # minha velocidade (m/ciclo)
        self.velocidade = 0.0
        self.stamina = 8000.0
        self.esforco = 1.0
        self.largura_visao = "normal"
        self.colisao = "none"

        # --- o que eu vejo
        self.bola = None            # Bola ou None
        self.jogadores = []         # lista de Jogador (memoria dos ultimos segundos)
        self.instante_visao = 0.0
        self.mensagens_colegas = []  # o que os colegas falaram (say), para usos futuros

        # --- comandos mandados neste ciclo que o servidor ainda nao executou
        self._pendentes = []
        self.tempo_corpo = 0        # ciclo do ultimo sense_body

    # ============================================================ parametros
    def param(self, nome, padrao):
        """Um valor do server_param (ex: 'ball_decay'). Usa o padrao se nao veio."""
        return self.server.get(nome, padrao)

    def tipo(self, nome, padrao):
        """Um valor do MEU tipo de jogador (player_type)."""
        return self.tipos.get(self.meu_tipo, {}).get(nome, padrao)

    @property
    def raio_chute(self):
        """Distancia ate onde a bola fica 'no pe' (da para chutar)."""
        return (self.tipo("kickable_margin", 0.7) + self.tipo("player_size", 0.3)
                + self.param("ball_size", 0.085))

    @property
    def raio_agarrar(self):
        """Ate onde o goleiro alcanca a bola com as maos."""
        return self.param("catchable_area_l", 1.2) * self.tipo("catchable_area_l_stretch", 1.0)

    @property
    def inercia(self):
        return self.tipo("inertia_moment", 5.0)

    @property
    def velocidade_maxima(self):
        return self.tipo("player_speed_max", 1.05)

    # ============================================================ receber mensagens
    def atualizar(self, msg):
        """Recebe um objeto do mensagens.py e atualiza o que o robo sabe.
        Devolve o objeto (para quem chamou poder olhar tambem)."""
        if isinstance(msg, mensagens.Corpo):
            self._corpo(msg)
        elif isinstance(msg, mensagens.Visao):
            self._visao(msg)
        elif isinstance(msg, mensagens.Audicao):
            self._audicao(msg)
        elif isinstance(msg, mensagens.Init):
            self.lado, self.numero = msg.lado, msg.numero
            self._mudar_modo(msg.modo)
        elif isinstance(msg, mensagens.Parametros):
            (self.server if msg.tipo == "server" else self.player).update(msg.valores)
        elif isinstance(msg, mensagens.TipoJogador):
            self.tipos[msg.id] = msg.valores
        elif isinstance(msg, mensagens.MudancaTipo):
            if msg.numero == self.numero and msg.tipo is not None:
                self.meu_tipo = msg.tipo
        return msg

    # ------------------------------------------------------------ sense_body
    def _corpo(self, c):
        """Chega no COMECO de todo ciclo. Os comandos do ciclo anterior ja
        foram executados pelo servidor, entao nada mais esta pendente."""
        self._pendentes.clear()
        self.tempo_corpo = c.tempo
        self.stamina, self.esforco = c.stamina, c.esforco
        self.angulo_cabeca = c.angulo_cabeca
        self.largura_visao = c.largura_visao
        self.colisao = c.colisao

        # minha velocidade: o servidor manda tamanho e direcao (relativa a cabeca)
        self.velocidade = c.velocidade
        self.vx, self.vy = polar(c.velocidade, self.corpo + self.angulo_cabeca + c.direcao_velocidade)

        passou = c.tempo - self.tempo       # quantos ciclos o jogo andou
        self.tempo = max(self.tempo, c.tempo)
        if passou <= 0:
            return

        # Estimativa ate a proxima visao ("navegacao estimada"): no servidor,
        # a cada ciclo  posicao += velocidade  e depois  velocidade *= decay.
        # O sense_body mostra a velocidade DEPOIS do decay, entao o quanto
        # andei no ultimo ciclo foi velocidade / decay.
        if self.x is not None and c.tempo > self.tempo_posicao:
            decay = self.tipo("player_decay", 0.4)
            self.x += self.vx / decay
            self.y += self.vy / decay
            self.tempo_posicao = c.tempo

        # a bola continua andando mesmo quando nao estou vendo
        if self.bola:
            decay = self.param("ball_decay", 0.94)
            for _ in range(min(passou, 20)):
                self.bola.x += self.bola.vx
                self.bola.y += self.bola.vy
                self.bola.vx *= decay
                self.bola.vy *= decay
            self.bola.tempo = self.tempo

    # ------------------------------------------------------------ see
    def _visao(self, v):
        agora = time.monotonic()
        self.instante_visao = agora
        if v.tempo > self.tempo:
            self.tempo = v.tempo

        if v.tempo > self.tempo_corpo:
            # visao de um ciclo novo chegou antes do sense_body dele: o que
            # estava pendente ja foi executado pelo servidor
            self._pendentes.clear()

        # Comandos que mandei NESTE ciclo ainda nao aconteceram quando o
        # servidor montou esta visao. Primeiro desfazemos o efeito deles,
        # usamos a visao, e no fim aplicamos de novo (passo 3).
        giro_pendente = sum(p[1] for p in self._pendentes if p[0] == "giro")
        pescoco_pendente = sum(p[1] for p in self._pendentes if p[0] == "pescoco")
        pescoco_na_visao = self.angulo_cabeca - pescoco_pendente

        # 1. onde estou e para onde minha CABECA aponta
        resultado = self._localizar(v.marcos)
        if resultado is None:
            if self.x is None:
                return          # sem bandeiras e sem ideia de onde estou: nao da para usar
            cabeca = self.corpo - giro_pendente + pescoco_na_visao
        else:
            cabeca, self.x, self.y = resultado
            self.corpo = normalizar(cabeca - pescoco_na_visao)
            self.instante_posicao, self.tempo_posicao = agora, v.tempo

        # 2. bola e jogadores, usando a posicao e o angulo da cabeca NO MOMENTO da visao
        self._ver_bola(v.bola, cabeca, v.tempo, agora)
        self._ver_jogadores(v.jogadores, cabeca, agora)
        if self.cobrei_no_ciclo is not None and self.bola and any(
                j.instante == agora and distancia(j.posicao, self.bola.posicao) < 1.5
                for j in self.jogadores):
            self.cobrei_no_ciclo = None     # outro jogador chegou na bola: libera

        # 3. aplico de novo o que mandei neste ciclo (giro do corpo e move)
        if resultado is not None:
            self.corpo = normalizar(self.corpo + giro_pendente)
        for tipo, *valores in self._pendentes:
            if tipo == "move":
                self.x, self.y = valores

    def _localizar(self, marcos):
        """Calcula (angulo da cabeca, x, y) a partir das bandeiras vistas.
        Explicacao do metodo no comeco deste arquivo."""
        sinal = -1 if self.lado == "r" else 1      # time direito: campo espelhado
        vistos = []
        for m in marcos:
            if m.distancia is None or m.nome not in MARCOS:
                continue
            rx, ry = MARCOS[m.nome]
            real = (sinal * rx, sinal * ry)                 # onde a bandeira esta no campo
            relativo = polar(m.distancia, m.direcao)        # onde ela esta para a minha cabeca
            vistos.append((m.distancia, real, relativo))
        if not vistos:
            return None
        vistos.sort()
        vistos = vistos[:10]                                # as 10 mais perto bastam

        # --- angulo da cabeca: media dos angulos calculados com cada PAR de bandeiras
        if len(vistos) >= 2:
            soma_x = soma_y = 0.0
            for i in range(len(vistos)):
                for j in range(i + 1, len(vistos)):
                    di, ri, vi = vistos[i]
                    dj, rj, vj = vistos[j]
                    seta_real = (rj[0] - ri[0], rj[1] - ri[1])
                    seta_vista = (vj[0] - vi[0], vj[1] - vi[1])
                    ang = angulo_de(*seta_real) - angulo_de(*seta_vista)
                    # peso: bandeiras longe uma da outra e perto de mim dao angulo melhor
                    peso = (math.hypot(*seta_real) / (di + dj)) ** 2
                    soma_x += peso * math.cos(math.radians(ang))
                    soma_y += peso * math.sin(math.radians(ang))
            cabeca = angulo_de(soma_x, soma_y)
        elif self.x is not None:
            cabeca = self.corpo + self.angulo_cabeca        # so 1 bandeira: usa o angulo que ja sabia
        else:
            return None

        # --- posicao: cada bandeira "aponta" onde eu estou; media com peso 1/distancia^2
        soma_x = soma_y = soma_peso = 0.0
        for d, real, relativo in vistos:
            gx, gy = self._girar(relativo, cabeca)
            peso = 1.0 / max(d, 1.0) ** 2
            soma_x += peso * (real[0] - gx)
            soma_y += peso * (real[1] - gy)
            soma_peso += peso
        x, y = soma_x / soma_peso, soma_y / soma_peso
        if abs(x) > MEIO_X + 15 or abs(y) > MEIO_Y + 15:
            return None             # deu um resultado absurdo: ignora
        return normalizar(cabeca), x, y

    @staticmethod
    def _girar(ponto, angulo):
        """Gira o ponto (x, y) pelo angulo (graus)."""
        r = math.radians(angulo)
        c, s = math.cos(r), math.sin(r)
        return ponto[0] * c - ponto[1] * s, ponto[0] * s + ponto[1] * c

    def _para_campo(self, distancia_, direcao, cabeca):
        """Objeto visto a (distancia, direcao) -> posicao (x, y) no campo."""
        dx, dy = polar(distancia_, cabeca + direcao)
        return self.x + dx, self.y + dy

    def _ver_bola(self, obj, cabeca, tempo, agora):
        if obj is None or obj.distancia is None:
            return
        bx, by = self._para_campo(obj.distancia, obj.direcao, cabeca)

        if obj.var_distancia is not None:
            # O servidor mandou quanto a distancia e a direcao mudaram
            # (bola perto). Com isso calculamos a velocidade da bola
            # (formula do manual, secao "visual sensor"):
            #   velocidade relativa = var_dist * e + var_dir * dist * e_perpendicular
            # onde e = direcao da bola. Depois somamos a minha velocidade.
            r = math.radians(cabeca + obj.direcao)
            ex, ey = math.cos(r), math.sin(r)
            giro = math.radians(obj.var_direcao) * obj.distancia
            vx = obj.var_distancia * ex - giro * ey + self.vx
            vy = obj.var_distancia * ey + giro * ex + self.vy
        elif self.bola and distancia(self.bola.posicao, (bx, by)) < 3:
            vx, vy = self.bola.vx, self.bola.vy      # continua com a velocidade prevista
        else:
            vx = vy = 0.0
        self.bola = Bola(bx, by, vx, vy, agora, tempo, obj.distancia)

    def _ver_jogadores(self, objetos, cabeca, agora):
        novos = []
        for obj in objetos:
            if obj.distancia is None:
                continue
            x, y = self._para_campo(obj.distancia, obj.direcao, cabeca)
            if obj.time is None:
                lado = "desconhecido"
            elif obj.time == self.nome_time:
                lado = "colega"
            else:
                lado = "adversario"
            corpo = normalizar(cabeca + obj.corpo) if obj.corpo is not None else None
            novos.append(Jogador(x, y, lado, obj.numero, obj.goleiro, corpo, agora))

        # Memoria: quem eu vi antes e AGORA esta fora do meu campo de visao
        # continua na lista por ate 3 segundos (provavelmente ainda esta la).
        # Quem estava dentro do campo de visao e nao apareceu, saiu dali.
        meia_visao = {"narrow": 22.5, "normal": 45, "wide": 90}.get(self.largura_visao, 45)
        identificados = {(j.lado, j.numero) for j in novos if j.numero is not None}
        vistos_agora = list(novos)
        for antigo in self.jogadores:
            idade = agora - antigo.instante
            if idade > (3.0 if antigo.numero is not None else 1.5):
                continue        # sem camisa nao da para ter certeza por muito tempo
            if antigo.numero is not None and (antigo.lado, antigo.numero) in identificados:
                continue        # e o mesmo jogador que acabei de ver
            direcao = normalizar(angulo_de(antigo.x - self.x, antigo.y - self.y) - cabeca)
            if abs(direcao) < meia_visao - 5:
                continue        # deveria estar no meu campo de visao e nao esta: saiu dali
            # Um jogador visto de longe nao tem numero: se agora vejo alguem
            # perto de onde ele estava, provavelmente e o mesmo (ele andou).
            raio = min(5.0, 2.0 + 6.0 * idade)
            if any(distancia(antigo.posicao, j.posicao) < raio for j in vistos_agora
                   if antigo.numero is None or j.numero is None):
                continue
            novos.append(antigo)
        self.jogadores = novos

    # ------------------------------------------------------------ hear
    def _audicao(self, a):
        if a.origem == "colega":
            self.mensagens_colegas = (self.mensagens_colegas + [a])[-10:]
        if a.origem != "juiz":
            return
        texto = a.texto
        if texto.startswith(("yellow_card", "red_card")):
            return                  # cartao: e um aviso, nao muda o modo de jogo
        # gol: goal_l_2 = o time esquerdo fez o 2o gol
        if texto.startswith("goal_") and texto[-1].isdigit():
            lado, gols = texto.split("_")[1], int(texto.split("_")[2])
            self.placar["nos" if lado == self.lado else "eles"] = gols
        self._mudar_modo(texto)

    def _mudar_modo(self, modo):
        self.modo = modo
        if modo != "play_on":
            self.cobrei_no_ciclo = None     # nova bola parada: a regra recomeca
        # o juiz avisa quando o goleiro agarra (goalie_catch_ball_l); depois
        # vem free_kick_l (tiro livre do goleiro) e, quando ele chuta, play_on
        if self.sou_goleiro and modo == f"goalie_catch_ball_{self.lado}":
            self.segurando = True
        elif modo != f"free_kick_{self.lado}":
            self.segurando = False

    # ============================================================ comandos que eu mando
    def registrar_comando(self, comando):
        """O executor chama isto ao mandar um comando, para o mundo ja saber
        o efeito dele sem esperar a proxima visao (que so vem a cada 150 ms)."""
        partes = comando.strip("()").split()
        if not partes:
            return
        nome, args = partes[0], partes[1:]
        try:
            if nome == "kick" and self.bola_parada() == "nos":
                self.cobrei_no_ciclo = self.tempo
            if nome == "turn":
                # o servidor gira menos se o robo estiver correndo (inercia)
                giro = float(args[0]) / (1 + self.inercia * self.velocidade)
                self.corpo = normalizar(self.corpo + giro)
                self._pendentes.append(("giro", giro))
            elif nome == "turn_neck":
                novo = max(-90.0, min(90.0, self.angulo_cabeca + float(args[0])))
                self._pendentes.append(("pescoco", novo - self.angulo_cabeca))
                self.angulo_cabeca = novo
            elif nome == "move":
                self.x, self.y = float(args[0]), float(args[1])
                self.vx = self.vy = 0.0
                self._pendentes.append(("move", self.x, self.y))
        except (IndexError, ValueError):
            pass

    # ============================================================ perguntas
    # Funcoes que os comportamentos usam para decidir o que fazer.

    @property
    def posicao(self):
        return (self.x, self.y) if self.x is not None else None

    @property
    def sei_onde_estou(self):
        return self.x is not None

    def distancia_ate(self, ponto):
        return distancia(self.posicao, ponto)

    def angulo_para(self, ponto):
        """Quantos graus girar o CORPO para ficar de frente para o ponto."""
        return normalizar(angulo_de(ponto[0] - self.x, ponto[1] - self.y) - self.corpo)

    def bola_conhecida(self, segundos=1.0):
        """True se vi a bola nos ultimos 'segundos'."""
        return (self.bola is not None and self.sei_onde_estou
                and time.monotonic() - self.bola.instante < segundos)

    def idade_bola(self):
        """Ha quantos segundos vi a bola pela ultima vez."""
        return time.monotonic() - self.bola.instante if self.bola else 99.0

    def distancia_bola(self):
        return self.distancia_ate(self.bola.posicao) if self.bola else 99.0

    def angulo_bola(self):
        return self.angulo_para(self.bola.posicao)

    def posso_tocar_na_bola(self):
        """False logo depois de eu cobrar uma bola parada, ate eu ver outro
        jogador chegar na bola. Por seguranca, depois de 300 ciclos (30 s)
        libera de qualquer jeito: uma falta e melhor que um robo parado."""
        if self.cobrei_no_ciclo is None:
            return True
        if self.tempo - self.cobrei_no_ciclo > 300:
            self.cobrei_no_ciclo = None
            return True
        return False

    def bola_no_pe(self):
        """Da para chutar? (a bola precisa estar dentro do raio de chute)"""
        return self.bola_conhecida(0.5) and self.distancia_bola() < self.raio_chute - 0.05

    def bola_no_futuro(self, ciclos):
        """Onde a bola vai estar daqui a 'ciclos' (ela perde 6% de velocidade por ciclo)."""
        b = self.bola
        decay = self.param("ball_decay", 0.94)
        andou = (1 - decay ** ciclos) / (1 - decay)     # soma de uma PG: 1 + d + d^2 + ...
        return (b.x + b.vx * andou, b.y + b.vy * andou)

    def colegas(self, segundos=2.0):
        agora = time.monotonic()
        return [j for j in self.jogadores if j.lado == "colega" and agora - j.instante < segundos]

    def adversarios(self, segundos=2.0):
        """Adversarios e jogadores sem time identificado (melhor ter cuidado com eles)."""
        agora = time.monotonic()
        return [j for j in self.jogadores
                if j.lado in ("adversario", "desconhecido") and agora - j.instante < segundos]

    def adversario(self, numero, segundos=3.0):
        agora = time.monotonic()
        return next((j for j in self.jogadores if j.lado == "adversario" and j.numero == numero
                     and agora - j.instante < segundos), None)

    def adversario_mais_perto(self, ponto):
        advs = self.adversarios()
        return min(advs, key=lambda j: distancia(j.posicao, ponto)) if advs else None

    def sou_o_mais_perto_da_bola(self, margem=1.0):
        """Entre os colegas que eu vi (sem contar o goleiro), sou eu quem
        chega primeiro na bola? Cada robo decide sozinho, com o que ve."""
        minha = self.distancia_bola()
        for c in self.colegas(1.5):
            if c.goleiro and not self.sou_goleiro:
                continue
            if distancia(c.posicao, self.bola.posicao) < minha - margem:
                return False
        return True

    def linha_impedimento(self):
        """x do penultimo adversario (o ultimo costuma ser o goleiro).
        Passar dessa linha no campo deles = impedimento."""
        xs = sorted((j.x for j in self.adversarios(3.0)), reverse=True)
        linha = xs[1] if len(xs) >= 2 else (xs[0] if xs else MEIO_X)
        if self.bola:
            linha = max(linha, self.bola.x)
        return max(linha, 0.0)

    def na_minha_area(self, ponto):
        return ponto[0] < -AREA_X and abs(ponto[1]) < AREA_Y

    # ------------------------------------------------------------ modo de jogo
    def modo_e_lado(self):
        """'kick_in_l' -> ('kick_in', 'l');  'goal_r_2' -> ('goal', 'r');  'play_on' -> ('play_on', None)"""
        partes = self.modo.split("_")
        if partes[-1].isdigit():
            partes = partes[:-1]
        if partes[-1] in ("l", "r"):
            return "_".join(partes[:-1]), partes[-1]
        return self.modo, None

    def bola_parada(self):
        """Quem cobra a bola parada agora? 'nos', 'eles' ou None (bola rolando)."""
        nome, lado = self.modo_e_lado()
        if lado is None:
            return None
        if nome in MODOS_A_FAVOR:
            return "nos" if lado == self.lado else "eles"
        if nome in MODOS_CONTRA:
            return "eles" if lado == self.lado else "nos"
        return None

    def pode_teleportar(self):
        """O comando move so funciona antes do Kick Off e depois de um gol."""
        nome, _ = self.modo_e_lado()
        return nome in ("before_kick_off", "goal")

    # ------------------------------------------------------------ resumo
    def resumo(self):
        """Uma linha com o que o robo sabe (usado na opcao --ver)."""
        if not self.sei_onde_estou:
            return "ainda nao sei onde estou (nao vi bandeiras)"
        partes = [f"eu ({self.x:5.1f},{self.y:5.1f}) virado {self.corpo:4.0f}°",
                  f"folego {self.stamina:4.0f}"]
        if self.bola_conhecida(3):
            b = self.bola
            partes.append(f"bola ({b.x:5.1f},{b.y:5.1f}) a {self.distancia_bola():4.1f} m"
                          f" vel {b.velocidade:.2f}")
        else:
            partes.append("bola: nao sei")
        partes.append(f"colegas {_lista(self.colegas())}")
        partes.append(f"adversarios {_lista(self.adversarios())}")
        return " | ".join(partes)


def _lista(jogadores):
    return " ".join(f"{j.numero or '?'}({j.x:.0f},{j.y:.0f})" for j in jogadores) or "-"
