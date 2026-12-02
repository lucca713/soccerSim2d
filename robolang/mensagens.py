"""Fase 3 do parser do protocolo: INTERPRETACAO das mensagens.

O protocolo.py transforma o texto em uma arvore de listas:
    ["see", 12, [["b"], 5.2, 3]]

Aqui damos SIGNIFICADO para essa arvore: cada tipo de mensagem vira um
objeto com nomes claros (dataclass):
    Visao(tempo=12, objetos=[ObjetoVisto(tipo="bola", distancia=5.2, direcao=3)])

Parecido com a analise semantica da RoboLang: a gramatica so diz que a
mensagem esta bem formada; aqui vemos o que cada pedaco QUER DIZER.

MENSAGENS QUE O SERVIDOR MANDA (manual, capitulo 4)
---------------------------------------------------
    (init l 1 before_kick_off)       resposta do init: lado, camisa, modo   -> Init
    (see TEMPO objeto...)            o que o robo ve                        -> Visao
    (sense_body TEMPO (stamina ...)) estado do proprio corpo                -> Corpo
    (hear TEMPO QUEM ...)            o que ouviu: juiz, colegas, treinador  -> Audicao
    (server_param (nome valor)...)   regras/constantes do jogo              -> Parametros
    (player_param (nome valor)...)   limites dos tipos de jogador           -> Parametros
    (player_type (id N) ...)         um tipo de jogador (velocidade, chute) -> TipoJogador
    (change_player_type 3 5)         o tecnico trocou o tipo do camisa 3    -> MudancaTipo
    (error ...) (warning ...)        o servidor reclamou de algo            -> Erro / Aviso
    (ok ...) (score ...) (think)     respostas de comandos                  -> Ok / Placar / Pensar
"""

from dataclasses import dataclass, field


# =================================================================== objetos

@dataclass
class ObjetoVisto:
    """Uma coisa dentro de uma mensagem (see ...).

    Exemplos:
        ((b) 5.2 3 -0.4 1)                  bola a 5,2 m, 3 graus, se aproximando
        ((f c) 11.1 -27)                    bandeira do centro do campo
        ((p "Azul" 1 goalie) 20 -29 0 0 45 45)  goleiro azul, olhando para 45 graus
        ((B) 1.2 170)                       bola PERTO e ATRAS (nao da para ver direito)

    Todas as direcoes sao em graus, RELATIVAS A CABECA do robo que esta
    vendo: 0 = bem na frente, positivo = para a direita, negativo = esquerda.
    """
    tipo: str                   # "bola", "jogador", "bandeira", "gol", "linha"
    nome: str                   # nome no protocolo: "b", "f c", "g r", "l t", "p"
    distancia: float = None     # metros (None se o servidor so mandou a direcao)
    direcao: float = 0.0        # graus, relativo a cabeca
    var_distancia: float = None  # quanto a distancia mudou desde o ultimo ciclo
    var_direcao: float = None   # quanto a direcao mudou desde o ultimo ciclo
    # so para jogadores:
    time: str = None            # nome do time (None se esta longe demais para ler)
    numero: int = None          # camisa (None se esta longe demais para ler)
    goleiro: bool = False
    corpo: float = None         # para onde o CORPO dele aponta (relativo a minha cabeca)
    cabeca: float = None        # para onde a CABECA dele aponta
    apontando: float = None     # para onde ele esta apontando o braco
    acao: str = None            # "chutando" ou "carrinho" (tackle)
    cartao: str = None          # "amarelo" ou "vermelho"
    # letra maiuscula ((B), (P), (F), (G)): perto mas fora do campo de visao
    so_sentiu: bool = False

    def __repr__(self):
        """Mostra so os campos preenchidos: Bola(distancia=5.2, direcao=3.0)"""
        campos = [f"{k}={v!r}" for k, v in vars(self).items()
                  if k not in ("tipo", "nome") and v not in (None, False)]
        return f"{self.tipo.capitalize()}[{self.nome}]({', '.join(campos)})"


@dataclass
class Init:
    lado: str           # "l" (esquerdo) ou "r" (direito)
    numero: int         # numero da camisa que o servidor deu
    modo: str           # modo de jogo, ex: "before_kick_off"


@dataclass
class Visao:
    tempo: int
    objetos: list = field(default_factory=list)

    # atalhos para filtrar os objetos
    @property
    def bola(self):
        return next((o for o in self.objetos if o.tipo == "bola"), None)

    @property
    def jogadores(self):
        return [o for o in self.objetos if o.tipo == "jogador"]

    @property
    def marcos(self):
        """Bandeiras e gols com nome: servem para o robo descobrir onde esta."""
        return [o for o in self.objetos if o.tipo in ("bandeira", "gol") and not o.so_sentiu]

    @property
    def linhas(self):
        return [o for o in self.objetos if o.tipo == "linha"]


@dataclass
class Corpo:
    """(sense_body ...): chega TODO ciclo, no comeco do ciclo."""
    tempo: int
    qualidade_visao: str = "high"   # "high" ou "low"
    largura_visao: str = "normal"   # "narrow" (60), "normal" (120) ou "wide" (180 graus)
    stamina: float = 8000           # folego atual (correr gasta, parado recupera)
    esforco: float = 1.0            # effort: cai quando o folego acaba (corre menos)
    capacidade: float = None        # stamina que ainda pode recuperar no jogo
    velocidade: float = 0.0         # m/ciclo
    direcao_velocidade: float = 0.0  # graus, relativo a cabeca
    angulo_cabeca: float = 0.0      # cabeca em relacao ao corpo (-90 a 90)
    contadores: dict = field(default_factory=dict)  # quantos kick, dash, turn... ja fez
    colisao: str = "none"           # bateu em: "ball", "player", "post" ou "none"
    cartao: str = "none"
    dados: dict = field(default_factory=dict)       # todo o resto, sem traduzir


@dataclass
class Audicao:
    """(hear ...): o que o robo ouviu."""
    tempo: int
    origem: str         # "juiz", "eu", "colega", "adversario", "treinador", "tecnico", "tecnico_adversario"
    texto: str          # a mensagem. Do juiz e o modo de jogo, ex: "goal_l_1"
    direcao: float = None   # de onde veio o som (graus)
    numero: int = None      # camisa de quem falou (so colegas)


@dataclass
class Parametros:
    tipo: str           # "server" ou "player"
    valores: dict


@dataclass
class TipoJogador:
    id: int
    valores: dict


@dataclass
class MudancaTipo:
    numero: int         # camisa que mudou de tipo
    tipo: int = None    # novo tipo (o servidor so conta para o proprio time)


@dataclass
class Erro:
    texto: str


@dataclass
class Aviso:
    texto: str


@dataclass
class Ok:
    itens: list


@dataclass
class Placar:
    tempo: int
    nosso: int
    deles: int


@dataclass
class Pensar:
    """(think): so aparece no modo sincrono do servidor."""


@dataclass
class Desconhecida:
    arvore: list


# =================================================================== interpretacao

def interpretar(arvore):
    """Recebe a arvore de protocolo.analisar() e devolve o objeto certo."""
    if not arvore or not isinstance(arvore[0], str):
        return Desconhecida(arvore)
    cabeca, resto = arvore[0], arvore[1:]
    funcao = TRADUTORES.get(cabeca)
    if funcao is None:
        return Desconhecida(arvore)
    try:
        return funcao(resto)
    except (IndexError, TypeError, ValueError):
        # mensagem com a forma certa mas com conteudo que nao esperavamos
        return Desconhecida(arvore)


def para_dicionario(itens):
    """Transforma uma lista de pares (nome valor...) em dicionario.

        [["stamina", 8000, 1], ["speed", 0, 0], ["arm", ["movable", 0]]]
        -> {"stamina": [8000, 1], "speed": [0, 0], "arm": {"movable": 0}}

    Um valor so vira escalar; varios viram lista; sub-pares viram dicionario
    (por isso a funcao chama a si mesma: e recursiva, como a gramatica).
    """
    d = {}
    for item in itens:
        if not isinstance(item, list) or not item:
            continue
        nome, valores = item[0], item[1:]
        if valores and all(isinstance(v, list) for v in valores):
            d[nome] = para_dicionario(valores)
        elif len(valores) == 1:
            d[nome] = valores[0]
        else:
            d[nome] = valores
    return d


# ---------------------------------------------------------------- (init ...)
def _init(resto):
    # (init l 1 before_kick_off)
    return Init(lado=resto[0], numero=int(resto[1]), modo=str(resto[2]))


# ---------------------------------------------------------------- (see ...)
# Os nomes que comecam com estas letras no protocolo:
TIPOS_OBJETO = {"b": "bola", "p": "jogador", "f": "bandeira", "g": "gol", "l": "linha",
                "B": "bola", "P": "jogador", "F": "bandeira", "G": "gol"}


def _see(resto):
    visao = Visao(tempo=int(resto[0]))
    for item in resto[1:]:
        obj = _objeto(item)
        if obj:
            visao.objetos.append(obj)
    return visao


def _objeto(item):
    """((nome...) numeros... [letras]) -> ObjetoVisto"""
    nome_lista, resto = item[0], item[1:]
    letra = nome_lista[0]
    if letra not in TIPOS_OBJETO:
        return None
    obj = ObjetoVisto(tipo=TIPOS_OBJETO[letra],
                      nome=" ".join(str(x) for x in nome_lista),
                      so_sentiu=letra.isupper())

    # jogador: (p "Time" numero goalie)  -- time, numero e goalie sao opcionais
    if obj.tipo == "jogador":
        if len(nome_lista) > 1:
            obj.time = nome_lista[1]
        if len(nome_lista) > 2:
            obj.numero = int(nome_lista[2])
        obj.goleiro = "goalie" in nome_lista[3:]

    # numeros depois do nome. A quantidade diz o que cada um e:
    #   1: direcao
    #   2: distancia direcao
    #   3: distancia direcao apontando
    #   4: distancia direcao var_distancia var_direcao
    #   6: ... corpo cabeca          7: ... corpo cabeca apontando
    nums = [x for x in resto if isinstance(x, (int, float))]
    letras = [x for x in resto if isinstance(x, str)]
    if len(nums) == 1:
        obj.direcao = float(nums[0])
    elif len(nums) >= 2:
        obj.distancia, obj.direcao = float(nums[0]), float(nums[1])
    if len(nums) == 3:
        obj.apontando = float(nums[2])
    if len(nums) >= 4:
        obj.var_distancia, obj.var_direcao = float(nums[2]), float(nums[3])
    if len(nums) >= 6:
        obj.corpo, obj.cabeca = float(nums[4]), float(nums[5])
    if len(nums) >= 7:
        obj.apontando = float(nums[6])

    # letras no final (so jogadores): k = chutando, t = carrinho, y/r = cartao
    if "k" in letras:
        obj.acao = "chutando"
    if "t" in letras:
        obj.acao = "carrinho"
    if "y" in letras:
        obj.cartao = "amarelo"
    if "r" in letras:
        obj.cartao = "vermelho"
    return obj


# ---------------------------------------------------------------- (sense_body ...)
def _sense_body(resto):
    # (sense_body 0 (view_mode high normal) (stamina 8000 1 130600) (speed 0 0)
    #             (head_angle 0) (kick 0) (dash 0) ... (collision none) ...)
    d = para_dicionario(resto[1:])
    corpo = Corpo(tempo=int(resto[0]), dados=d)

    visao = d.get("view_mode", ["high", "normal"])
    corpo.qualidade_visao, corpo.largura_visao = visao[0], visao[1]

    stamina = d.get("stamina", [8000, 1])
    stamina = stamina if isinstance(stamina, list) else [stamina]
    corpo.stamina = float(stamina[0])
    if len(stamina) > 1:
        corpo.esforco = float(stamina[1])
    if len(stamina) > 2:
        corpo.capacidade = float(stamina[2])

    velocidade = d.get("speed", [0, 0])
    corpo.velocidade, corpo.direcao_velocidade = float(velocidade[0]), float(velocidade[1])
    corpo.angulo_cabeca = float(d.get("head_angle", 0))

    for nome in ("kick", "dash", "turn", "say", "turn_neck", "catch", "move", "change_view"):
        if nome in d:
            corpo.contadores[nome] = int(d[nome])

    colisao = d.get("collision", "none")
    corpo.colisao = colisao if isinstance(colisao, str) else " ".join(map(str, colisao))
    falta = d.get("foul", {})
    if isinstance(falta, dict):
        corpo.cartao = str(falta.get("card", "none"))
    return corpo


# ---------------------------------------------------------------- (hear ...)
def _hear(resto):
    # (hear 0 referee play_on)           juiz
    # (hear 6 self "oi time")            eu mesmo falei
    # (hear 6 151 our 2 "vem")           colega camisa 2, vindo de 151 graus
    # (hear 6 151 opp "vem")             adversario (nao diz a camisa)
    # (hear 6 coach "msg")               treinador (offline coach)
    # (hear 6 online_coach_left "msg")   tecnico de um dos times
    tempo, quem = int(resto[0]), resto[1]
    texto = str(resto[-1])

    if quem == "referee":
        return Audicao(tempo, "juiz", texto)
    if quem == "self":
        return Audicao(tempo, "eu", texto)
    if quem == "coach":
        return Audicao(tempo, "treinador", texto)
    if isinstance(quem, str) and quem.startswith("online_coach_"):
        # o lado vem no nome; quem chama (mundo.py) decide se e o nosso
        return Audicao(tempo, "tecnico_" + quem[-1], texto)
    if isinstance(quem, (int, float)):
        direcao = float(quem)
        if len(resto) > 3 and resto[2] == "our":
            return Audicao(tempo, "colega", texto, direcao, int(resto[3]))
        if len(resto) > 2 and resto[2] == "opp":
            return Audicao(tempo, "adversario", texto, direcao)
        return Audicao(tempo, "desconhecido", texto, direcao)
    return Audicao(tempo, "desconhecido", texto)


# ---------------------------------------------------------------- parametros
def _server_param(resto):
    return Parametros("server", para_dicionario(resto))


def _player_param(resto):
    return Parametros("player", para_dicionario(resto))


def _player_type(resto):
    valores = para_dicionario(resto)
    return TipoJogador(int(valores.get("id", 0)), valores)


def _change_player_type(resto):
    # (change_player_type 3 5) para o proprio time; (change_player_type 3) para o outro
    return MudancaTipo(int(resto[0]), int(resto[1]) if len(resto) > 1 else None)


# ---------------------------------------------------------------- respostas
def _texto(resto):
    return " ".join(str(x) for x in resto)


def _score(resto):
    # (score TEMPO NOSSO DELES)
    return Placar(int(resto[0]), int(resto[1]), int(resto[2]))


# =================================================================== resumo (opcao --traducao)

def resumo(msg):
    """Uma linha com as partes IMPORTANTES que foram tiradas da mensagem.
    Usado pela opcao --traducao para mostrar o que o parser entendeu."""
    if isinstance(msg, Init):
        lado = "esquerdo" if msg.lado == "l" else "direito"
        return f"conectado no lado {lado}, camisa {msg.numero}, modo {msg.modo}"

    if isinstance(msg, Visao):
        partes = [f"ciclo {msg.tempo}"]
        b = msg.bola
        if b:
            partes.append(f"BOLA a {b.distancia} m, {b.direcao:+.0f} graus")
        for j in msg.jogadores:
            quem = j.time or "time ?"
            numero = f" {j.numero}" if j.numero else ""
            goleiro = " (goleiro)" if j.goleiro else ""
            partes.append(f"JOGADOR {quem}{numero}{goleiro} a {j.distancia} m, {j.direcao:+.0f} graus")
        if msg.marcos:
            perto = min(msg.marcos, key=lambda o: o.distancia or 999)
            partes.append(f"{len(msg.marcos)} bandeiras/gols (mais perto: {perto.nome} a {perto.distancia} m)")
        return " | ".join(partes)

    if isinstance(msg, Corpo):
        c = msg.contadores
        return (f"ciclo {msg.tempo} | folego {msg.stamina:.0f} | velocidade {msg.velocidade:.2f} "
                f"| cabeca {msg.angulo_cabeca:+.0f} graus | ja fez: turn={c.get('turn', 0)} "
                f"dash={c.get('dash', 0)} kick={c.get('kick', 0)} turn_neck={c.get('turn_neck', 0)}")

    if isinstance(msg, Audicao):
        if msg.origem == "juiz":
            return f"ciclo {msg.tempo} | o JUIZ disse: {msg.texto}"
        quem = msg.origem + (f" {msg.numero}" if msg.numero else "")
        return f"ciclo {msg.tempo} | ouvi {quem}: \"{msg.texto}\""

    if isinstance(msg, Parametros):
        exemplos = ", ".join(f"{k}={msg.valores[k]}" for k in
                             ("ball_decay", "ball_size", "catchable_area_l", "half_time")
                             if k in msg.valores)
        return f"{len(msg.valores)} regras do {msg.tipo}" + (f" (ex: {exemplos})" if exemplos else "")

    if isinstance(msg, TipoJogador):
        v = msg.valores
        return (f"tipo {msg.id}: velocidade max {v.get('player_speed_max')}, "
                f"inercia {v.get('inertia_moment')}, alcance do chute {v.get('kickable_margin')}")

    if isinstance(msg, (Erro, Aviso)):
        return f"o servidor reclamou: {msg.texto}"

    return str(msg)


TRADUTORES = {
    "init": _init,
    "see": _see,
    "sense_body": _sense_body,
    "hear": _hear,
    "server_param": _server_param,
    "player_param": _player_param,
    "player_type": _player_type,
    "change_player_type": _change_player_type,
    "error": lambda r: Erro(_texto(r)),
    "warning": lambda r: Aviso(_texto(r)),
    "ok": lambda r: Ok(list(r)),
    "score": _score,
    "think": lambda r: Pensar(),
}
