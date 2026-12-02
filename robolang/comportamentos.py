"""COMPORTAMENTOS: o "cerebro" de cada robo.

Um comportamento e uma funcao chamada TODO ciclo (10 vezes por segundo).
Ela olha o mundo do robo (robo.mundo) e devolve o comando deste ciclo,
usando as habilidades (habilidades.py).

    correr        corre para frente
    seguir_bola   persegue a bola (sem chutar)
    atacar        atacante sozinho: pega a bola, dribla para o gol e chuta
    defender      goleiro: fica entre a bola e o gol, agarra e repoe a bola
    ir_para       vai ate um ponto e fica la olhando a bola
    marcar        fica colado em um adversario, entre ele e o nosso gol
    jogar         jogador de TIME: decide sozinho entre buscar a bola, passar,
                  driblar, chutar ou voltar para a posicao dele na formacao

PARA CRIAR UM COMPORTAMENTO NOVO
--------------------------------
1. escreva uma funcao  def meu_comportamento(robo):  que devolve um comando;
2. coloque ela no dicionario COMPORTAMENTOS (no fim do arquivo);
3. adicione o comando na linguagem (semantico.py e gerador.py).

Cada robo decide SOZINHO, so com o que ele mesmo ve (como manda a regra da
RoboCup: um jogador nao pode ler a memoria do outro).

Cada decisao tambem escreve em  robo.acao  o que o robo esta fazendo
("passe para (10, 5)", "chute ao gol"...). A opcao --ver mostra isso: e o
jeito mais facil de entender (e consertar) o que o time esta pensando.
"""

import habilidades as h
from mundo import AREA_X, GOL_ADVERSARIO, MEIO_X, MEIO_Y, MEU_GOL, angulo_de, distancia, \
    distancia_ponto_segmento, polar

# Formacao usada pelo 'jogar' quando o programa nao posiciona o robo (4-4-2).
# Numero do robo -> posicao base (x, y). Tudo no proprio campo (x negativo).
FORMACAO_PADRAO = {
    1: (-50, 0),
    2: (-36, -20), 3: (-38, -7), 4: (-38, 7), 5: (-36, 20),
    6: (-20, -22), 7: (-22, -7), 8: (-22, 7), 9: (-20, 22),
    10: (-6, -8), 11: (-6, 8),
}


# =================================================================== simples

def correr(robo):
    potencia = robo.args[0] if robo.args else 100
    return f"(dash {potencia})"


def seguir_bola(robo):
    m = robo.mundo
    if not m.bola_conhecida(0.6):
        robo.acao = "procurando a bola"
        return h.procurar_bola(m)
    if m.bola_no_pe():
        robo.acao = "com a bola"
        return h.virar_para(m, m.bola.posicao)      # chegou: fica do lado dela
    robo.acao = "indo na bola"
    return h.interceptar(m)


def ir_para(robo):
    """Vai ate (x, y) e, chegando, fica de frente para a bola."""
    m = robo.mundo
    if not m.sei_onde_estou:
        return h.procurar_bola(m)
    alvo = (robo.args[0], robo.args[1])
    robo.acao = f"indo para {_p(alvo)}"
    comando = h.ir_para(m, alvo, tolerancia=1.0)
    if comando is None and m.bola_conhecida(2):
        comando = h.virar_para(m, m.bola.posicao)
    return comando


# =================================================================== atacar

def atacar(robo):
    """Atacante individual: busca a bola, dribla em direcao ao gol e chuta
    quando estiver perto. Nao passa a bola (para isso use 'jogar')."""
    m = robo.mundo
    if not m.bola_conhecida(0.6):
        robo.acao = "procurando a bola"
        return h.procurar_bola(m)
    if m.bola_parada() == "eles" or not m.posso_tocar_na_bola():
        robo.acao = "esperando (nao posso tocar na bola agora)"
        return h.virar_para(m, m.bola.posicao)
    if not m.bola_no_pe():
        robo.acao = "indo na bola"
        return h.interceptar(m)
    if m.bola_parada() == "nos":
        # na cobranca nao da para driblar (nao posso tocar 2 vezes): chuto
        robo.acao = "cobranca: chute para o ataque"
        return h.chutar_para(m, (min(m.bola.x + 30, MEIO_X), 0.0))
    if distancia(m.bola.posicao, GOL_ADVERSARIO) < 25:
        alvo = alvo_do_chute(m)
        robo.acao = f"chute ao gol {_p(alvo)}"
        return h.chutar_para(m, alvo)
    robo.acao = "drible"
    return h.conduzir(m, direcao_do_drible(m))


# =================================================================== decisoes com a bola

def alvo_do_chute(m):
    """Para onde chutar no gol: testamos 5 pontos entre as traves e
    escolhemos o mais longe dos adversarios (normalmente o goleiro)."""
    b = m.bola.posicao
    melhor, folga_melhor = GOL_ADVERSARIO, -1.0
    for y in (-5.5, -3.0, 0.0, 3.0, 5.5):
        alvo = (MEIO_X, y)
        folga = min((distancia_ponto_segmento(j.posicao, b, alvo) for j in m.adversarios(3)),
                    default=10.0)
        if folga > folga_melhor:
            melhor, folga_melhor = alvo, folga
    return melhor


def melhor_passe(m):
    """Escolhe o colega para quem passar, ou None se nao tiver passe seguro.

    Um passe e SEGURO se nenhum adversario estiver perto da linha da bola
    ate o colega, nem perto do colega. Entre os seguros, preferimos o que
    deixa a bola mais perto do gol adversario."""
    b = m.bola.posicao
    impedimento = m.linha_impedimento()
    melhor, nota_melhor = None, -999.0
    for c in m.colegas(1.5):
        if c.goleiro:
            continue                      # recuar para o goleiro da falta (back pass)
        d = distancia(b, c.posicao)
        if not 4 < d < 35:
            continue
        if c.x > impedimento + 0.5 and c.x > 0:
            continue                      # colega impedido
        alvo = (c.x + 1.0, c.y)           # passa um pouco na frente dele
        seguro = True
        folga = 10.0
        for adv in m.adversarios(2):
            na_linha = distancia_ponto_segmento(adv.posicao, b, alvo)
            perto_dele = distancia(adv.posicao, alvo)
            folga = min(folga, perto_dele)
            if na_linha < max(1.5, 0.12 * distancia(b, adv.posicao)) or perto_dele < 2.5:
                seguro = False
                break
        if not seguro:
            continue
        nota = c.x + 0.5 * folga - 0.2 * abs(d - 15)
        if nota > nota_melhor:
            melhor, nota_melhor = alvo, nota
    return melhor


def direcao_do_drible(m):
    """Para onde conduzir: testamos direcoes em leque na frente do gol e
    escolhemos a mais livre de adversarios (e dentro do campo)."""
    b = m.bola.posicao
    para_o_gol = angulo_de(GOL_ADVERSARIO[0] - b[0], GOL_ADVERSARIO[1] - b[1])
    melhor, folga_melhor = None, -1.0
    for desvio in (0, -20, 20, -40, 40, -60, 60):
        dx, dy = polar(6.0, para_o_gol + desvio)
        ponto = (b[0] + dx, b[1] + dy)
        if abs(ponto[0]) > MEIO_X - 1 or abs(ponto[1]) > MEIO_Y - 1:
            continue
        folga = min((distancia(j.posicao, ponto) for j in m.adversarios(2)), default=20.0)
        folga -= abs(desvio) * 0.03       # prefere ir reto para o gol
        if folga > folga_melhor:
            melhor, folga_melhor = ponto, folga
    return melhor or GOL_ADVERSARIO


def jogada_com_a_bola(robo):
    """O que fazer quando a bola esta no meu pe. Em ordem:
        1. perto do gol           -> chuta
        2. colega melhor na frente -> passa
        3. adversario em cima     -> passa para qualquer colega livre, ou chutao
        4. caminho livre          -> conduz (drible) para o gol
    """
    m = robo.mundo
    b = m.bola.posicao
    if distancia(b, GOL_ADVERSARIO) < 22:
        alvo = alvo_do_chute(m)
        robo.acao = f"chute ao gol {_p(alvo)}"
        return h.chutar_para(m, alvo)

    passe = melhor_passe(m)
    adv = m.adversario_mais_perto(b)
    pressionado = adv is not None and distancia(adv.posicao, b) < 4

    if passe and (passe[0] > b[0] + 5 or pressionado):
        robo.acao = f"passe para {_p(passe)}"
        return h.chutar_para(m, passe, velocidade_chegada=0.9)
    if pressionado:
        # chutao para frente, longe do adversario
        alvo = (min(b[0] + 30, MEIO_X), max(-25.0, min(25.0, b[1] * 1.3)))
        robo.acao = f"chutao para {_p(alvo)} (pressionado)"
        return h.chutar_para(m, alvo)
    robo.acao = "drible"
    return h.conduzir(m, direcao_do_drible(m))


def _p(ponto):
    """(10.123, -5.0) -> '(10, -5)': para as mensagens de robo.acao."""
    return f"({ponto[0]:.0f}, {ponto[1]:.0f})"


# =================================================================== jogar (time)

def posicao_base(robo):
    if robo.base is not None:
        return robo.base
    return FORMACAO_PADRAO.get(robo.numero, (-20, 0))


def posicao_em_jogo(robo):
    """Onde o robo deve ficar quando nao esta com a bola: a posicao base
    da formacao andando junto com a bola (o time sobe quando ataca e
    desce quando defende), sem ficar impedido.

    Meio-campo e ataque (base com x > -15) sobem MAIS quando a bola esta no
    campo adversario, para ter gente perto da area recebendo passe."""
    m = robo.mundo
    bx, by = posicao_base(robo)
    bola = m.bola.posicao if m.bola else (0.0, 0.0)
    x = bx + 0.6 * bola[0]
    if bx > -15 and bola[0] > 0:
        x += 0.3 * bola[0]
    y = by * 0.8 + 0.35 * bola[1]
    x = max(-MEIO_X + 3, min(x, MEIO_X - 5))
    y = max(-MEIO_Y + 2, min(y, MEIO_Y - 2))
    if x > 0:
        x = min(x, m.linha_impedimento() - 1.0)
    return (x, y)


def posicao_de_saida(robo):
    """Posicao para o Kick Off (tem que ser no proprio campo)."""
    x, y = posicao_base(robo)
    return (min(x, -1.0), y)


def jogar(robo):
    """Jogador completo de time. A ordem das perguntas importa:

        nao sei onde estou?            -> giro para ver bandeiras
        antes do Kick Off / depois de gol -> teleporto para a posicao de saida
        sou goleiro?                   -> comportamento de goleiro
        nao sei da bola?               -> procuro
        bola parada DELES              -> fico na posicao, longe da bola
        bola parada NOSSA              -> o mais perto cobra, o resto se posiciona
        bola no meu pe                 -> passo, driblo ou chuto
        sou o mais perto da bola       -> vou nela
        senao                          -> vou para a minha posicao
    """
    m = robo.mundo
    e = robo.estado
    if not m.sei_onde_estou:
        robo.acao = "procurando bandeiras"
        return h.procurar_bola(m)

    if m.pode_teleportar():
        if e.get("teleportou_no_modo") != m.modo:
            e["teleportou_no_modo"] = m.modo
            x, y = posicao_de_saida(robo)
            robo.acao = "indo para a posicao de saida"
            return f"(move {x:g} {y:g})"
        robo.acao = "esperando o Kick Off"
        return h.virar_para(m, m.bola.posicao if m.bola else (0, 0))

    if robo.goleiro:
        return defender(robo)

    if not m.bola_conhecida(1.0):
        robo.acao = "procurando a bola"
        return h.procurar_bola(m)

    quem = m.bola_parada()
    b = m.bola.posicao

    if quem == "eles":
        robo.acao = "bola parada deles: longe da bola"
        return ficar_longe_da_bola(robo, posicao_em_jogo(robo))

    if quem == "nos":
        if m.na_minha_area(b):
            return voltar_para_posicao(robo)           # tiro de meta / bola do goleiro
        if m.sou_o_mais_perto_da_bola(margem=0.5) and m.posso_tocar_na_bola():
            if m.bola_no_pe():
                passe = melhor_passe(m)
                if passe:
                    robo.acao = f"cobranca: passe para {_p(passe)}"
                    return h.chutar_para(m, passe, velocidade_chegada=0.9)
                alvo = (min(b[0] + 25, MEIO_X), b[1] * 0.5)
                robo.acao = f"cobranca: chute para {_p(alvo)}"
                return h.chutar_para(m, alvo)
            robo.acao = "indo cobrar"
            return h.interceptar(m)
        return voltar_para_posicao(robo)

    # bola rolando (play_on). Se acabei de cobrar, espero outro tocar na bola.
    if not m.posso_tocar_na_bola():
        return voltar_para_posicao(robo)
    if m.bola_no_pe():
        return jogada_com_a_bola(robo)
    if m.sou_o_mais_perto_da_bola() or m.distancia_bola() < 2.5:
        robo.acao = "indo na bola"
        return h.interceptar(m)
    return voltar_para_posicao(robo)


def voltar_para_posicao(robo):
    m = robo.mundo
    alvo = posicao_em_jogo(robo)
    robo.acao = f"na posicao {_p(alvo)}"
    # so corre com tudo se estiver longe E a bola estiver atras de mim
    # (time sendo atacado); senao trota, para guardar folego
    urgente = m.distancia_ate(alvo) > 10 and m.bola is not None and m.bola.x < m.x
    comando = h.ir_para(m, alvo, potencia=100 if urgente else 60, tolerancia=1.5)
    if comando is None and m.bola:
        comando = h.virar_para(m, m.bola.posicao, tolerancia=20)
    return comando


def ficar_longe_da_bola(robo, alvo):
    """Na bola parada do adversario a regra manda ficar a 9,15 m da bola."""
    m = robo.mundo
    b = m.bola.posicao
    d = distancia(alvo, b)
    if d < 10:
        # empurra o alvo para fora do circulo de 10 m em volta da bola
        ang = angulo_de(alvo[0] - b[0], alvo[1] - b[1]) if d > 0.1 else 180.0
        dx, dy = polar(10.0, ang)
        alvo = (b[0] + dx, b[1] + dy)
    comando = h.ir_para(m, alvo, potencia=80, tolerancia=1.5)
    return comando or h.virar_para(m, b, tolerancia=20)


# =================================================================== marcar

def marcar(robo):
    """Marca o adversario de camisa robo.args[0]: fica entre ele e o nosso
    gol, a 1,5 m dele. Se a bola chegar perto, disputa ela."""
    m = robo.mundo
    if not m.sei_onde_estou:
        return h.procurar_bola(m)
    if m.bola_conhecida(1.0) and m.bola_parada() != "eles" and m.posso_tocar_na_bola():
        if m.bola_no_pe():
            return jogada_com_a_bola(robo)
        if m.distancia_bola() < 4 and m.sou_o_mais_perto_da_bola():
            robo.acao = "disputando a bola"
            return h.interceptar(m)

    alvo = m.adversario(int(robo.args[0]))
    robo.acao = f"marcando o {robo.args[0]}" if alvo else f"procurando o {robo.args[0]}"
    if alvo is None:
        # nao sei onde ele esta: olho em volta (o pescoco ja varre sozinho)
        return h.procurar_bola(m) if not m.bola_conhecida(2) else h.virar_para(m, m.bola.posicao, 30)
    ang = angulo_de(MEU_GOL[0] - alvo.x, MEU_GOL[1] - alvo.y)
    dx, dy = polar(1.5, ang)
    comando = h.ir_para(m, (alvo.x + dx, alvo.y + dy), tolerancia=0.8)
    if comando is None and m.bola:
        comando = h.virar_para(m, m.bola.posicao)
    return comando


# =================================================================== goleiro

def defender(robo):
    """Goleiro. Agora que ele sabe a propria posicao (mundo.py), a logica e:

        segurando a bola      -> teleporta para um lugar livre da area e repoe
        tiro de meta nosso    -> vai na bola e chuta longe
        bola na area e dentro do alcance -> agarra (catch)
        bola no pe fora da area -> chuta para longe (nao pode agarrar)
        bola vindo para a area  -> vai interceptar
        senao                   -> fica na linha entre a bola e o centro do gol
    """
    m = robo.mundo
    e = robo.estado
    if not m.sei_onde_estou:
        robo.acao = "procurando bandeiras"
        return h.procurar_bola(m)

    # --- 1. com a bola nas maos
    if m.segurando:
        return repor_bola(robo)
    e["moveu_com_a_bola"] = False

    if not m.bola_conhecida(0.8):
        robo.acao = "procurando a bola"
        return h.procurar_bola(m)
    b = m.bola.posicao
    quem = m.bola_parada()

    # --- 2. tiro de meta / falta nossa dentro da area: o goleiro cobra
    if quem == "nos" and m.na_minha_area(b) and m.posso_tocar_na_bola():
        if m.bola_no_pe():
            return repor_chutando(robo)
        robo.acao = "indo cobrar"
        return h.interceptar(m)
    if quem is not None:
        return posicao_goleiro(robo)

    # Acabei de chutar? Nao encosto de novo tao cedo: a bola esta indo
    # embora, e tocar de novo depois de uma cobranca e falta.
    if m.tempo - e.get("chutou_no_ciclo", -999) < 20 or not m.posso_tocar_na_bola():
        return posicao_goleiro(robo)

    # --- 3. agarrar. So vale com a bola na nossa area, e o servidor nao
    #        deixa tentar de novo logo depois de uma tentativa (catch_ban_cycle)
    proxima = m.bola_no_futuro(1)
    alcanca = min(m.distancia_bola(), m.distancia_ate(proxima)) < m.raio_agarrar - 0.1
    pode = m.tempo - e.get("ultimo_catch", -999) > m.param("catch_ban_cycle", 5)
    if alcanca and m.na_minha_area(b) and pode:
        e["ultimo_catch"] = m.tempo
        robo.acao = "agarrando"
        return f"(catch {m.angulo_para(proxima):.0f})"

    # --- 4. bola no pe (fora da area ou sem poder agarrar): afasta
    if m.bola_no_pe():
        return repor_chutando(robo)

    # --- 5. a bola vai entrar na area? vai nela (sem sair da area)
    encontro = h.ponto_de_interceptacao(m)
    dentro = encontro[0] < -AREA_X + 2 and abs(encontro[1]) < 22
    perigo = m.na_minha_area(m.bola_no_futuro(10)) or m.na_minha_area(b)
    if perigo and dentro and (m.sou_o_mais_perto_da_bola(margem=0) or m.distancia_bola() < 6):
        robo.acao = "saindo na bola"
        return h.interceptar(m)

    return posicao_goleiro(robo)


def posicao_goleiro(robo):
    """Fica na linha entre a bola e o centro do gol, um pouco a frente da
    linha do gol. Quanto mais perto a bola, mais ele sai."""
    m = robo.mundo
    robo.acao = "protegendo o gol"
    if not m.bola:
        return h.ir_para(m, (MEU_GOL[0] + 2, 0)) or h.procurar_bola(m)
    b = m.bola.posicao
    ang = angulo_de(b[0] - MEU_GOL[0], b[1] - MEU_GOL[1])
    saida = max(1.5, min(5.0, distancia(b, MEU_GOL) * 0.12))
    dx, dy = polar(saida, ang)
    alvo = (max(MEU_GOL[0] + 1.0, MEU_GOL[0] + dx), max(-6.0, min(6.0, dy)))
    return h.ir_para(m, alvo, tolerancia=0.7) or h.virar_para(m, b)


def repor_bola(robo):
    """Goleiro segurando a bola: pode se teleportar (move) dentro da area.
    Escolhe o lado com menos adversarios, espera um pouco olhando o campo
    (para achar colegas) e repoe com passe ou chute longo."""
    m = robo.mundo
    e = robo.estado
    if not e.get("moveu_com_a_bola"):
        e["moveu_com_a_bola"] = True
        e["segurou_no_ciclo"] = m.tempo
        de_cima = sum(1 for j in m.adversarios(5) if j.y < 0)
        de_baixo = sum(1 for j in m.adversarios(5) if j.y >= 0)
        y = 12.0 if de_cima > de_baixo else -12.0
        robo.acao = "com a bola: indo para o lado livre da area"
        return f"(move {-AREA_X - 2:g} {y:g})"
    if m.tempo - e.get("segurou_no_ciclo", m.tempo) < 15:
        robo.acao = "com a bola: olhando os colegas"
        return h.girar(m, 45)        # olha em volta procurando colegas
    if m.bola_no_pe():
        return repor_chutando(robo)
    return None


def repor_chutando(robo):
    m = robo.mundo
    robo.estado["chutou_no_ciclo"] = m.tempo
    passe = melhor_passe(m)
    if passe and distancia(passe, MEU_GOL) > 20:
        robo.acao = f"repondo: passe para {_p(passe)}"
        return h.chutar_para(m, passe, velocidade_chegada=1.0)
    b = m.bola.posicao
    lado = 1 if b[1] >= 0 else -1
    alvo = (b[0] + 40, lado * 25.0)            # chutao para a lateral, longe do gol
    robo.acao = f"repondo: chutao para {_p(alvo)}"
    return h.chutar_para(m, alvo)


# =================================================================== tabela

COMPORTAMENTOS = {
    "correr": correr,
    "seguir_bola": seguir_bola,
    "atacar": atacar,
    "defender": defender,
    "ir_para": ir_para,
    "marcar": marcar,
    "jogar": jogar,
}
