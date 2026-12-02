# Recomendo fazer os clones na pasta robocup, para centralizar todos os arquivos

# --- Librcsc ---
# Biblioteca base para desenvolvimento do time simulado
#https://github.com/helios-base/librcsc

sudo apt update
sudo apt install build-essential libboost-all-dev autoconf automake libtool


git clone https://github.com/helios-base/librcsc.git
cd librcsc

./bootstrap
./configure --disable-unit-test
make

# Instala no diretorio padrão usr/local
sudo make install

cd ..

pwd
# --- Helios ---
#https://github.com/helios-base/helios-base

sudo apt update
sudo apt install build-essential libboost-all-dev

git clone https://github.com/helios-base/helios-base.git

cd helios-base
./bootstrap
./configure
make

pwd

cd src
./start.sh

# Com o ambiente rodando, os agentes devem aparecer em campo

# --- Cyrus2D ---
# OBS: Cyrus é um fork do Helios, melhorado com base no algoritmo campeão de 2021
# Ele vai solicitar a Librcsc, então recomendo instalar ela depois do Helios
# https://github.com/Cyrus2D/Cyrus2DBase

pwd

cd ../..

git clone https://github.com/Cyrus2D/Cyrus2DBase.git

sudo apt update
sudo apt install build-essential libboost-all-dev cmake
sudo apt install libeigen3-dev

git clone https://github.com/Cyrus2D/CppDNN.git
cd CppDNN
mkdir build
cd build
cmake ..
make
sudo make install
cd ../../Cyrus2DBase

rm src/player/bhv_penalty_kick.cpp
mv ../bhv_penalty_kick.cpp src/player

rm src/coach/sample_coach.cpp
mv ../sample_coach.cpp src/coach

pwd
mkdir build
cd build
cmake ..

# Ao rodar o Make, vai dar um monte de erro, por que a biblioteca Librcsc teve algumas mudanças
# As opções são: mudar algumas linhas do Cyrus ou executar a Lib numa versão antiga (sendo que ela ta sendo usada pela Helios)
# então vamos alterar algumas linhas do Cyrus

# Caso você esteja usando os mesmos caminhos que eu, você vai modificar o arquivo
# ~/robocup/Cyrus2DBase/src/player/bhv_penalty_kick.cpp
# Procure a seguinte linha:
# Dentro do arquivo, mude as linhas 74, 191, 283 e 445
# Original: const PenaltyKickState * state = wm.penaltyKickState();
# Alterado: const PenaltyKickState & state = wm.penaltyKickState();

# Explicação: A biblioteca mudou o time de retorno da função, então adequamos o tipo da variavel
# * indica um ponteiro, então o acesso as propriedades é com ->
# Mudamos para & (referencia), então agora acessamos com .

# Depois disso, procure todos os usos da variavel "state" e mude a chamada de atributo/função
# Linhas 78, 80, 95, 97, 112, 114, 130, 193, 287, 447, 451, 452
# Original: state->time().cycle()
# Alterado: state.time().cycle()

# Temos outro problema de compatibilidade, vamos para o arquivo 
# ~/robocup/Cyrus2DBase/src/coach/sample_coach.cpp
# Linha 181 até 191, Comente esse if inteiro (Usa comentario em bloco /* codigo */)
# if ( config().useTeamGraphic() )

make

# Para executar os agentes (Com o ambiente rodando)
cd bin
./start.sh

# Pronto, ambos agentes funcionando
# Você pode executar o campo (rcsoccersim), e ambos os agentes
# Depois, no monitor, va até Referee e clique em "Kick Off"
# Eles devem começar a jogar
