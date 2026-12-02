"""HABILIDADES: as acoes basicas de um jogador.

Cada funcao recebe o Mundo do robo (mundo.py) e devolve UM comando do
protocolo, como "(dash 80)" ou "(kick 100 -20)". Os comportamentos
(comportamentos.py) combinam essas habilidades para jogar.

    ir_para(m, ponto)        gira e corre ate um ponto do campo
    interceptar(m)           corre para onde a bola VAI estar (nao onde ela esta)
    chutar_para(m, ponto)    calcula a forca e a direcao do chute
    conduzir(m, ponto)       chute fraquinho para frente: o drible
    procurar_bola(m)         gira para achar a bola
    olhar(m, ciclo)          mexe o PESCOCO para enxergar mais coisas
    girar(m, angulo)         gira o corpo compensando a inercia

FISICA DO SERVIDOR (o que precisamos saber para as contas)
----------------------------------------------------------
- A cada ciclo:  posicao += velocidade;  depois  velocidade *= decay.
  Bola: decay 0,94 (perde 6% por ciclo).  Jogador: decay 0,4.
- dash P   : acelera o jogador  P * 0,006 * esforco  (no maximo ~1 m/ciclo).
- turn M   : gira  M / (1 + inercia * velocidade)  graus. Parado gira tudo;
             correndo gira bem menos.
- kick P D : acelera a bola  P * 0,027 * eficiencia  na direcao D (relativa
             ao corpo). A eficiencia cai se a bola estiver de lado/atras ou
             longe do pe:
                 eficiencia = 1 - 0,25 * angulo/180 - 0,25 * distancia/kickable_margin
"""

import math

from mundo import MEIO_X, MEIO_Y, angulo_de, distancia, normalizar, polar


# =================================================================== girar e andar

def girar(m, angulo):
    """Gira o corpo 'angulo' graus. Se estiver correndo, pede mais para
    compensar a inercia (o servidor divide por 1 + inercia * velocidade)."""
    momento = angulo * (1 + m.inercia * m.velocidade)
    momento = max(-180.0, min(180.0, momento))
    return f"(turn {momento:.0f})"


def potencia_com_folego(m, potencia):
    """Correr gasta folego (stamina). Se o folego acabar, o jogador fica
    lento pelo resto do jogo (o 'esforco' cai). Entao, com pouco folego,
    corremos so o que o corpo recupera por ciclo (~45)."""
    recupera = m.tipo("stamina_inc_max", 45)
    if m.stamina < 2000:
        return min(potencia, recupera)
    if m.stamina < 3500:
        return min(potencia, 60)
    return potencia


def ir_para(m, ponto, potencia=100, tolerancia=1.0):
    """Vai ate o ponto. Devolve None quando ja chegou (mais perto que 'tolerancia')."""
    d = m.distancia_ate(ponto)
    if d < tolerancia:
        return None
    angulo = m.angulo_para(ponto)

    # Perto do ponto da para correr de lado ou de costas sem girar
    # (dash com direcao), que e mais rapido do que gastar um ciclo girando.
    if d < 2.5 and abs(angulo) < 100:
        return f"(dash {potencia_com_folego(m, min(potencia, 30 + d * 30)):.0f} {angulo:.0f})"

    # Longe: se nao estiver de frente, gira primeiro. Quanto mais longe o
    # ponto, mais preciso o angulo precisa ser.
    limite = max(8.0, math.degrees(math.atan2(tolerancia, d)))
    if abs(angulo) > limite:
        return girar(m, angulo)
    # freia chegando: sem freio o jogador passa direto do ponto
    p = min(potencia, 30 + d * 25)
    return f"(dash {potencia_com_folego(m, p):.0f})"


def procurar_bola(m):
    """Nao sei onde a bola esta: gira 60 graus (a visao normal cobre 90)."""
    return "(turn 60)"


def virar_para(m, ponto, tolerancia=15):
    """Fica de frente para o ponto. None se ja estiver de frente."""
    angulo = m.angulo_para(ponto)
    return girar(m, angulo) if abs(angulo) > tolerancia else None


# =================================================================== bola

def ciclos_ate(m, ponto):
    """Quantos ciclos eu levo para chegar no ponto (estimativa simples)."""
    d = max(0.0, m.distancia_ate(ponto) - m.raio_chute * 0.7)
    giro = 1 if abs(m.angulo_para(ponto)) > 20 and d > 2.5 else 0
    return giro + d / (m.velocidade_maxima * 0.9) + 1


def ponto_de_interceptacao(m, maximo=50):
    """Onde eu alcanco a bola? Testamos os proximos ciclos: o primeiro em que
    eu chego antes (ou junto) da bola e o ponto de encontro."""
    for t in range(0, maximo + 1):
        p = m.bola_no_futuro(t)
        if ciclos_ate(m, p) <= t:
            return p
    return m.bola_no_futuro(maximo)


def interceptar(m, potencia=100):
    """Corre para o ponto onde vai encontrar a bola."""
    alvo = ponto_de_interceptacao(m)
    # nao adianta correr para fora do campo atras da bola
    alvo = (max(-MEIO_X - 2, min(MEIO_X + 2, alvo[0])), max(-MEIO_Y - 2, min(MEIO_Y + 2, alvo[1])))
    comando = ir_para(m, alvo, potencia, tolerancia=0.4)
    if comando is None:
        # ja estou no ponto, mas a bola ainda nao chegou ao pe: chega mais perto dela
        angulo = m.angulo_bola()
        comando = f"(dash 40 {angulo:.0f})" if abs(angulo) < 100 else girar(m, angulo)
    return comando


def chutar_para(m, ponto, velocidade_chegada=None):
    """Chuta a bola para o ponto.

    velocidade_chegada = None  -> chute o mais forte possivel (para o gol)
    velocidade_chegada = 0.8   -> a bola chega no ponto andando 0,8 m/ciclo (passe)

    Conta da forca: a bola perde 6% por ciclo, entao para ela andar d metros
    e chegar com velocidade v_fim, ela precisa sair com
        v_inicio = d * (1 - 0,94) + v_fim
    (vem da soma da PG: d = (v_inicio - v_fim) / (1 - 0,94)).
    """
    b = m.bola
    decay = m.param("ball_decay", 0.94)
    v_max = m.param("ball_speed_max", 3.0)
    d = distancia(b.posicao, ponto)
    if velocidade_chegada is None:
        v = v_max
    else:
        v = min(v_max, d * (1 - decay) + velocidade_chegada)

    # velocidade que a bola precisa ter, menos a que ela ja tem = o que o chute precisa dar
    direcao = angulo_de(ponto[0] - b.x, ponto[1] - b.y)
    qx, qy = polar(v, direcao)
    ax, ay = qx - b.vx, qy - b.vy
    aceleracao = min(math.hypot(ax, ay), m.param("ball_accel_max", 2.7))

    # eficiencia do chute (bola de lado ou longe do pe = chute mais fraco)
    angulo_bola = abs(m.angulo_bola())
    longe_do_pe = max(0.0, m.distancia_bola() - m.tipo("player_size", 0.3) - m.param("ball_size", 0.085))
    eficiencia = 1 - 0.25 * angulo_bola / 180 - 0.25 * longe_do_pe / m.tipo("kickable_margin", 0.7)
    potencia = aceleracao / (m.param("kick_power_rate", 0.027) * max(eficiencia, 0.1))
    potencia = min(potencia, m.param("maxpower", 100))

    direcao_chute = normalizar(angulo_de(ax, ay) - m.corpo)
    return f"(kick {potencia:.0f} {direcao_chute:.0f})"


def conduzir(m, ponto, passo=4.0):
    """Drible: empurra a bola uns metros na direcao do ponto, para depois
    correr atras dela. A bola chega la quase parando (0,3 m/ciclo)."""
    b = m.bola
    direcao = angulo_de(ponto[0] - b.x, ponto[1] - b.y)
    dx, dy = polar(passo, direcao)
    return chutar_para(m, (b.x + dx, b.y + dy), velocidade_chegada=0.3)


# =================================================================== olhar

VARREDURA = [-80, -40, 0, 40, 80, 40, 0, -40]


def olhar(m, ciclo):
    """Comando para o PESCOCO (turn_neck). Ele pode ser mandado no mesmo
    ciclo de um dash/turn/kick, entao o robo corre para um lado e olha para
    outro, como um jogador de verdade.

    - nao sabe da bola: varre de um lado para o outro;
    - a informacao da bola esta velha (> 0,25 s) ou a bola esta perto
      (< 10 m): olha para a bola, porque ela pode ter sido chutada;
    - senao: olha para a bola, mas a cada 10 ciclos da uma olhada de 2
      ciclos para os lados, para ver colegas e adversarios.
    A cabeca vai de -90 a 90 graus em relacao ao corpo.
    """
    if not m.sei_onde_estou:
        return None
    if not m.bola_conhecida(1.5):
        alvo = VARREDURA[(ciclo // 2) % len(VARREDURA)]
    elif m.idade_bola() > 0.25 or m.distancia_bola() < 10 or ciclo % 10 < 8:
        alvo = m.angulo_para(m.bola_no_futuro(1))
    else:
        alvo = VARREDURA[(ciclo // 10) % len(VARREDURA)]
    alvo = max(-90.0, min(90.0, alvo))
    giro = alvo - m.angulo_cabeca
    if abs(giro) < 5:
        return None
    return f"(turn_neck {giro:.0f})"
