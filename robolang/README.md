# RoboLang

Linguagem para controlar robôs no RoboCup Soccer Simulator 2D (`rcssserver`).

O projeto tem **dois compiladores**, um em cada direção da conversa com o servidor:

```
            ESCREVER (compilador da RoboLang)                          LER (parser do protocolo)
programa.rob → léxico → sintático → semântico → gerador → executor ⇄ rcssserver
                                                             ▲          │
                                                             │          ▼  "(see 12 ((b) 5.2 3) ...)"
                                                     comportamentos   protocolo.py   léxico + sintático
                                                       habilidades    mensagens.py   significado
                                                             ▲          │
                                                             └─ mundo.py ◄┘  onde estou, bola, colegas
```

- **Escrever:** você escreve um programa simples (`jogar(amarelo, 2)`) e o compilador
  traduz para o protocolo do servidor (`(dash 100)`, `(kick 80 -20)`...).
- **Ler:** o servidor responde com mensagens como `(see 12 ((b) 5.2 3) ((f c) 11 -27))`.
  O parser do protocolo lê essas mensagens com uma gramática, e o modelo de mundo
  calcula onde o robô está, onde está a bola e onde estão colegas e adversários.

## Arquivos

| Arquivo             | O que faz                                                         |
|---------------------|-------------------------------------------------------------------|
| **Compilador da RoboLang** |                                                            |
| `lexico.py`         | 1. Análise léxica: texto → tokens                                 |
| `sintatico.py`      | 2. Análise sintática: tokens → AST (descendente recursivo)         |
| `semantico.py`      | 3. Análise semântica: tipos, limites, robô conectado              |
| `gerador.py`        | 4. Geração de código intermediário (estilo assembly)              |
| `executor.py`       | 5. Execução: roda o código e conversa com o servidor por UDP      |
| `robolang.py`       | Programa principal (linha de comando)                             |
| **Parser do protocolo** |                                                               |
| `protocolo.py`      | Léxico + sintático das mensagens do servidor (S-expressions)      |
| `mensagens.py`      | Dá significado à árvore: `Visao`, `Corpo`, `Audicao`, `Parametros`... |
| **Inteligência**    |                                                                   |
| `mundo.py`          | O que cada robô sabe: localização, bola, jogadores, juiz, regras  |
| `habilidades.py`    | Ações básicas: ir até um ponto, interceptar, chutar, driblar, olhar |
| `comportamentos.py` | O "cérebro": `jogar`, `atacar`, `defender`, `marcar`...           |

## Como usar

1. Abra o simulador em um terminal: `rcsoccersim`
2. Em outro terminal:
   ```
   cd ~/"Área de trabalho/soccerSim2d/robolang"
   python3 robolang.py exemplos/jogo_5x5.rob
   ```
3. Quando aparecer a mensagem, clique em **Referee → Kick Off** no monitor.

Opções:

```
python3 robolang.py programa.rob --fases      # mostra tokens, AST e código gerado
python3 robolang.py programa.rob --compilar   # só compila, sem servidor
python3 robolang.py programa.rob --ver        # mostra o que cada robô sabe e pensa (1x por segundo)
python3 robolang.py programa.rob --detalhado  # mostra todo comando enviado e o motivo
python3 robolang.py programa.rob --protocolo  # mostra TODA a conversa: -> enviado, <- recebido do servidor
python3 robolang.py programa.rob --traducao   # mostra o que o parser tirou de cada mensagem do servidor
                                              # (use junto com --protocolo para ver cru e traduzido)
python3 robolang.py --comandos                # lista os comandos da linguagem
python3 protocolo.py "(see 0 ((b) 5 3))"      # mostra as 3 fases do parser do protocolo
```

Para começar a programar, use o arquivo de treino **`meu_robo.rob`** (comentado passo a
passo): `python3 robolang.py meu_robo.rob --protocolo`.

## Gramática da RoboLang (EBNF)

```
programa  ::= { comando }
comando   ::= chamada [ ';' ]
            | 'repetir' NUM '{' { comando } '}'
chamada   ::= ID '(' [ argumento { ',' argumento } ] ')'
argumento ::= NUM | ID

ID  ::= [a-zA-Z_][a-zA-Z0-9_]*
NUM ::= -?[0-9]+(\.[0-9]+)?
comentário: '#' ou '//' até o fim da linha
```

## Comandos

| Comando                              | O que faz                                    |
|--------------------------------------|----------------------------------------------|
| `conectar(time, n)`                  | `(init time (version 15))`                   |
| `goleiro(time, n)`                   | `(init time (version 15) (goalie))`          |
| `posicionar(time, n, x, y)`          | `(move x y)`; também vira a posição base do `jogar` |
| `correr(time, n [, potencia])`       | `(dash potencia)` a cada ciclo               |
| `girar(time, n, graus)`              | `(turn graus)`                               |
| `chutar(time, n, potencia [, dir])`  | `(kick potencia dir)`                        |
| `parar(time, n)`                     | para de mandar comandos                      |
| `seguir_bola(time, n)`               | corre para onde a bola **vai estar** e para do lado dela |
| `atacar(time, n)`                    | busca a bola, dribla para o gol e chuta de perto |
| `defender(time, n)`                  | goleiro: fica entre a bola e o gol, agarra e repõe |
| **`jogar(time, n)`**                 | **jogador de time**: busca a bola, passa, dribla, chuta, cobra faltas e volta para a posição. Com goleiro, defende. |
| **`ir_para(time, n, x, y)`**         | corre até (x, y) e fica lá olhando a bola    |
| **`marcar(time, n, camisa)`**        | fica colado no adversário dessa camisa, entre ele e o nosso gol |
| `esperar(ciclos)`                    | deixa passar N ciclos (1 ciclo = 0,1 s)      |
| `aguardar_inicio()`                  | espera o Kick Off                            |
| `repetir N { ... }`                  | laço                                         |

Os comandos de `correr` até `marcar` são **comportamentos**: rodam a cada ciclo até o
robô receber outro comportamento ou `parar`.

### Montando um time com `jogar`

```
goleiro(amarelo, 1)
conectar(amarelo, 2)
posicionar(amarelo, 1, -50, 0)
posicionar(amarelo, 2, -30, -12)    # essa é a posição base dele na formação
aguardar_inicio()
jogar(amarelo, 1)
jogar(amarelo, 2)
```

- A posição do `posicionar` é a **posição base** do robô. Sem a bola, ele fica nela,
  mas acompanhando o jogo: o time sobe quando ataca e desce quando defende.
- Sem `posicionar`, o `jogar` usa a formação 4-4-2 da tabela `FORMACAO_PADRAO` em
  `comportamentos.py` (1 goleiro, 2–5 defesa, 6–9 meio, 10–11 ataque) e se posiciona
  sozinho antes do Kick Off e depois de cada gol.
- Com a bola, a ordem de decisão é: perto do gol → **chuta**; colega livre mais à
  frente → **passa**; adversário em cima → passa ou dá um **chutão**; caminho livre →
  **dribla** para o lado com menos adversários.
- Só o robô que está mais perto da bola vai nela. Cada robô decide isso sozinho, com
  o que ele mesmo vê.
- Bola parada: se é nossa, o mais perto cobra e não toca de novo até outro jogador
  tocar (é a regra). Se é deles, todos ficam a 10 m da bola.

## Parser do protocolo (`protocolo.py` + `mensagens.py`)

As mensagens do servidor são **S-expressions**: parênteses dentro de parênteses, em
qualquer profundidade. Regex não dá conta disso, mas uma gramática dá:

```
mensagem ::= lista FIM
lista    ::= '(' { elemento } ')'
elemento ::= lista | NOME | NUM | TEXTO
```

São as mesmas fases de um compilador:

```
$ python3 protocolo.py '(see 12 ((b) 5.2 3 -0.4 1) ((p "Azul" 1 goalie) 20.1 -29))'
1. TOKENS:  ABRE NOME('see') NUM(12) ABRE ABRE NOME('b') FECHA NUM(5.2) ...
2. ARVORE:  ['see', 12, [['b'], 5.2, 3, -0.4, 1], [['p', 'Azul', 1, 'goalie'], 20.1, -29]]
3. OBJETO:  Visao(tempo=12, objetos=[Bola[b](distancia=5.2, direcao=3.0, var_distancia=-0.4, ...),
                                     Jogador[p Azul 1 goalie](distancia=20.1, time='Azul', goleiro=True ...)])
```

Mensagens entendidas: `init`, `see` (bola, jogadores com time/camisa/goleiro/direção do
corpo, bandeiras, gols, linhas, objetos "sentidos" atrás), `sense_body` (fôlego,
velocidade, pescoço, contadores, colisão, cartão), `hear` (juiz, colegas, adversários,
técnico), `server_param`, `player_param`, `player_type`, `change_player_type`,
`error`, `warning`, `ok`, `score` e `think`.

## Modelo de mundo (`mundo.py`)

O servidor nunca diz "você está em (x, y)". O robô só sabe a distância e a direção do
que vê. O `mundo.py` faz as contas:

- **Localização por bandeiras:** sabemos a posição real das ~55 bandeiras do campo. Com
  duas bandeiras vistas ao mesmo tempo dá para calcular para onde o robô está virado e
  onde ele está. Com mais bandeiras, tiramos a média. **Medido no servidor: erro médio
  de 7 cm e 0,3°.**
- **Bola:** posição e **velocidade** (com a fórmula do manual, a partir de quanto a
  distância e a direção mudaram). Entre uma visão e outra, a bola é "andada" com a
  física do servidor (perde 6% por ciclo). Assim o robô corre para onde a bola **vai
  estar**.
- **Jogadores:** colegas e adversários com posição, camisa e se é goleiro. Quem sai do
  campo de visão fica na memória por alguns segundos.
- **Juiz:** modo de jogo, placar, de quem é a bola parada, goleiro segurando a bola.
- **Regras do servidor:** valores como o alcance do chute e a área do goleiro vêm do
  `server_param` / `player_type`, e não de números escritos à mão.

Sistema de coordenadas: **cada time vê o campo como se atacasse para a direita**
(x negativo = próprio campo, gol adversário em x = 52,5). Para o time da direita as
bandeiras são espelhadas, então o mesmo código serve para os dois lados.

## Entendendo o que o time está fazendo

`--ver` mostra, a cada segundo, o que cada robô sabe e o que ele decidiu:

```
--- ciclo 312 | play_on | amarelo 0 x azul 0
  [ amarelo 5] jogar  eu (12.1, 13.7) virado 0° | folego 8000 | bola (20.1, 15.4) a 8.2 m vel 0.52 | colegas 4(31,20) | adversarios 4(22,17) ...
               -> indo na bola
```

`--detalhado` mostra cada comando enviado e o motivo: `[amarelo 4] (kick 100 -3)   <- chute ao gol (52, -3)`.

## Como criar um comando novo

Exemplo: `recuar(time, n)`, que faz o robô correr para trás.

1. **`semantico.py`**: adicione a assinatura em `COMANDOS`:
   ```python
   "recuar": {"params": ["time", "robo"], "opcionais": [],
              "desc": "corre para tras"},
   ```
2. **`gerador.py`**: diga o que ele vira, em `chamada()`:
   ```python
   elif n == "recuar":
       self.emitir("COMPORTAMENTO", a[0], a[1], "recuar")
   ```
3. **`comportamentos.py`**: escreva a função e coloque no dicionário `COMPORTAMENTOS`:
   ```python
   def recuar(robo):
       robo.acao = "recuando"           # aparece no --ver
       return "(dash -60)"

   COMPORTAMENTOS = { ..., "recuar": recuar }
   ```
   Dentro do comportamento você tem `robo.mundo` (tudo o que o robô sabe) e as
   habilidades (`h.ir_para`, `h.interceptar`, `h.chutar_para`, `h.conduzir`...).

O léxico e o parser não mudam: todo comando tem a mesma forma `nome(argumentos)`.

## Exemplos

- `exemplos/seguir_bola.rob`: um robô persegue a bola.
- `exemplos/demo.rob`: laço `repetir`, giros, atacante e goleiro.
- `exemplos/partida.rob`: 2 contra 2, com goleiro e atacante nos dois times.
- `exemplos/marcacao.rob`: `marcar` e `ir_para`.
- `exemplos/jogo_5x5.rob`: 5 contra 5 com `jogar` (o mais fácil para começar um time).
- `exemplos/time_completo.rob`: 11 contra 11 com a formação padrão.
- `exemplos/com_erro.rob`: mostra uma mensagem de erro semântico.

## Observações sobre o servidor

- Antes do **Kick Off** o relógio do jogo fica parado. Só o `jogar` se mexe antes,
  para se posicionar. Os outros comportamentos esperam o Kick Off.
- O servidor numera os jogadores pela ordem de conexão. Se você conectar o robô 3
  primeiro, ele vira o camisa 1 no servidor (o compilador avisa). No `marcar`, o número
  é a **camisa** do adversário.
- O executor espera o `sense_body` de cada robô (que chega no começo de todo ciclo)
  para decidir, então nunca manda dois comandos no mesmo ciclo. Medido com 22 robôs:
  nenhum ciclo perdido.
- Todos os robôs rodam no mesmo programa, mas **cada um decide só com o que ele mesmo
  vê** (um não lê a memória do outro). Para competir oficialmente, a regra exige um
  processo por jogador. Isso dá para fazer rodando um `robolang.py` por robô.
