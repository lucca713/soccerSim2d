# --- SERVER ---
# Roda a simulação e a comunicação
git clone https://github.com/rcsoccersim/rcssserver

# Bibliotecas necessárias
sudo apt update
sudo apt install build-essential automake autoconf libtool flex bison libboost-all-dev

cd rcssserver
# Você pode alterar a pasta de instalação usando ./configure --prefix=YOUR_INSTALLATION_DIR
mkdir build
cd build
cmake ..
make
sudo make install
# Configura as bibliotecas
sudo ldconfig

cd ../..

# --- MONITOR ---
# Usado para ver a simulação (ele conecta com o Server) ou ver playback usando logs
git clone https://github.com/rcsoccersim/rcssmonitor

# Bibliotecas necessárias
sudo apt install build-essential automake autoconf libtool libboost-all-dev qtbase5-dev qt5-qmake libfontconfig1-dev libaudio-dev libxt-dev libglib2.0-dev libxi-dev libxrender-dev

cd rcssmonitor

# Você pode alterar a pasta de instalação usando ./configure --prefix=YOUR_INSTALLATION_DIR
mkdir build
cd build
cmake ..
make
sudo make install

# Configura as bibliotecas
sudo ldconfig

# Caso ambos estejam funcionando
rcsoccersim
