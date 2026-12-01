#include <FastLED.h>
#include <Stepper.h>
#include <Servo.h>
#include <RotaryEncoder.h>
#include <EEPROM.h>
#include <GFButton.h>


#define laser 12
#define LED_VOZ 5  //LED que acende conforme o volume da fala (PWM)
#define DATA_PIN 4  //pino do arduino conectado a fita de LEDS WS2812B
#define LED_TYPE WS2812B
#define COLOR_ORDER GRB  //Ordem das cores na fita de led WS2812B
#define NUM_LEDS 800     //numero de leds na fita
#define BRIGHTNESS 96
#define NUM_ORBITAS 8
#define LIMITE_GIRO 1024  //passos para cada lado a partir do 0 (2048 = 1 volta, então 1024 = 180°), para os fios não enroscarem
#define TEMPO_PLANETA 5000  // tempo que o planeta fica aceso (ms)

CRGB leds[NUM_LEDS];
CRGB corOrbitas[NUM_ORBITAS] = { CRGB::Red, CRGB::Green, CRGB::Blue, CRGB::Red, CRGB::Green, CRGB::Blue, CRGB::Red, CRGB::Green };

unsigned long instanteAnterior[NUM_ORBITAS] = {};
int progresso[NUM_ORBITAS] = {};
int orbitas[NUM_ORBITAS][2] = { { 0, 59 }, { 60, 89 }, { 90, 106 }, { 107, 127 }, { 128, 148 }, { 149, 169 }, { 170, 190 }, { 191, 211 } };
int numeroOrbita = 1;
int numeroPergunta = 1;

bool cadastrar = false;
bool ativarPlaneta = false;
bool menuInicial = false;
bool perguntaExibida = false;
bool orbitaAtiva[NUM_ORBITAS] = {};
bool perguntaInicial = false;
bool planetaAceso[8] = {};
unsigned long tempoPlaneta[8] = {};

struct Planeta {
  String nome;
  int led;
  CRGB cor;
};

Planeta planetas[8] = {
  { "mercurio", 30, CRGB::Gray },
  { "venus", 75, CRGB::Yellow },
  { "terra", 98, CRGB::Blue },
  { "marte", 117, CRGB::Red },
  { "jupiter", 138, CRGB::Orange },
  { "saturno", 159, CRGB::Gold },
  { "urano", 180, CRGB::Cyan },
  { "netuno", 201, CRGB::DarkBlue }
};

RotaryEncoder encoder(2, 3);
Stepper motorPasso(2048, 8, 10, 9, 11);
Servo servo;
int pinoDoServo = 6;
int pot1 = A0;
GFButton botao(A1);
GFButton botao2(A2);

int posicaoAnterior = 0;
int etapa = 0;

int passoAtual = 0;
int anguloVertical = 0;
int indiceConstelacao = -1;

char nomes[9][20] = { "FENIX", "PEGASO", "ORION", "ANDROMEDA", "URSA MAIOR", "URSA MENOR", "CAO MAIOR", "CAO MENOR", "CRUZEIRO DO SUL"};
int coordenadas[9][2];  // giro, angulo
int endereco = 0;

unsigned long int tempoAnt = 0;
bool laserLigado = 0;

int cliques = 0;                   // cliques rápidos seguidos no botao2
unsigned long int ultimoClique = 0;

void setup() {
  Serial.begin(9600);
  delay(3000);

  // tell FastLED about the LED strip configuration
  FastLED.addLeds<LED_TYPE, DATA_PIN, COLOR_ORDER>(leds, NUM_LEDS).setCorrection(TypicalLEDStrip);

  FastLED.setBrightness(BRIGHTNESS);

  carregarOrbitas();

  FastLED.clear();
  FastLED.show();

  motorPasso.setSpeed(15);
  servo.attach(pinoDoServo);
  servo.write(anguloVertical);
  pinMode(pot1, INPUT);

  pinMode(laser, OUTPUT);
  digitalWrite(laser, LOW);

  pinMode(LED_VOZ, OUTPUT);

  attachInterrupt(digitalPinToInterrupt(2), tickDoEncoder, CHANGE);
  attachInterrupt(digitalPinToInterrupt(3), tickDoEncoder, CHANGE);

  botao.setPressHandler(guardaCoord);
  botao2.setPressHandler(apertouBotao2);
  botao2.setReleaseHandler(soltouBotao2);

  EEPROM.get(endereco, coordenadas);
}

void loop() {
  if (laserLigado && millis() - tempoAnt >= 3000) {
    digitalWrite(laser, LOW);
    laserLigado = 0;

    // volta para o 0 pra desenroscar depois que acabou de apontar (depois que desligou o laser)
    motorPasso.step(-passoAtual);
    passoAtual = 0;
  }

  botao.process();
  botao2.process();
  atualizarOrbitas();
  atualizarPlanetas();

  if (perguntaInicial) {
    String texto = leTexto();

    if (texto == "mapear constelacao") {
      Serial.println("QUAL CONSTELACAO VOCE QUER MAPEAR?");
      etapa = 1;
      perguntaInicial = false;

    } else if (texto == "cadastrar orbita") {
      etapa = 3;
      cadastrar = true;
      menuInicial = false;
      perguntaExibida = false;
      numeroPergunta = 1;
      perguntaInicial = false;

    } else if (texto == "sair") {
      Serial.println("SAINDO DO MODO DE MAPEAR");
      perguntaInicial = false;

    } else if (texto.startsWith("volume:")) {
      processarComando(texto);  // volume não tira do menu

    } else if (texto != "") {
      Serial.println("SAINDO DO MODO DE MAPEAR");
      perguntaInicial = false;
      processarComando(texto);  // trata como comando normal (ex: marte)
    }
  }

   if (!perguntaInicial && etapa == 0) {
    String texto = leTexto();
    if (texto != "") {
      processarComando(texto);
    }
  }

  else if (!perguntaInicial && etapa == 1) {
    String texto = leTexto();
    if (texto != "") {
      indiceConstelacao = procuraConstelacao(texto);
      if (indiceConstelacao == -1) {
        Serial.println("CONSTELACAO NAO ENCONTRADA. TENTE DE NOVO");
      } else {
        Serial.println("1. APONTE PARA A CONSTELACAO");
        Serial.println("2. APERTE O BOTAO DO ENCODER");
        posicaoAnterior = encoder.getPosition();
        etapa = 2;
      }
    }
  }

  else if (!perguntaInicial && etapa == 2) {
    int valorPot1 = analogRead(pot1);
    anguloVertical = map(valorPot1, 0, 1023, 0, 180);
    servo.write(anguloVertical);

    int posicao = encoder.getPosition();
    if (posicao != posicaoAnterior) {
      int passos = (posicao - posicaoAnterior) * 5;
//      motorPasso.step(passos);
//      passoAtual += passos; (trocado por soma com constrain para nao enroscar fio)
      int destino = constrain(passoAtual + passos, -LIMITE_GIRO, LIMITE_GIRO);  // não deixa passar do limite
      motorPasso.step(destino - passoAtual);
      passoAtual = destino;
    }
    posicaoAnterior = posicao;
  }

  else if (!perguntaInicial && etapa == 3) {
    exibirPerguntas();

    String texto = leTexto();

    if (texto != "") {
      processarCadastro(texto);
    }
  }

  delay(15);
}

void orbita(int numero, CRGB cor) {

  int inicio = orbitas[numero][0];
  int fim = orbitas[numero][1];

  unsigned long instanteAtual = millis();

  if (instanteAtual - instanteAnterior[numero] >= 200) {
    instanteAnterior[numero] = instanteAtual;

    // Apaga o LED anterior
    if (progresso[numero] > 0) {
      leds[inicio + progresso[numero] - 1] = CRGB::Black;
    }

    // Acende o próximo LED
    leds[inicio + progresso[numero]] = cor;

    progresso[numero]++;

    // Quando chegar ao fim, apaga
    if (inicio + progresso[numero] > fim) {
      orbitaAtiva[numero] = false;
      leds[inicio + progresso[numero] - 1] = CRGB::Black;
    }

    FastLED.show();
  }
}

void atualizarOrbitas() {
  for (int i = 0; i < 8; i++) {
    if (orbitaAtiva[i]) {
      orbita(i, corOrbitas[i]);
    }
  }
}

void atualizarPlanetas() {
  for (int i = 0; i < 8; i++) {
    if (planetaAceso[i] && millis() - tempoPlaneta[i] >= TEMPO_PLANETA) {
      leds[planetas[i].led] = CRGB::Black;
      FastLED.show();
      planetaAceso[i] = false;
    }
  }
}

void exibirPerguntas() {
  if (!perguntaExibida) {
    if (menuInicial) {
      Serial.println("Deseja cadastrar órbita, ativar orbita ou ativar planeta?");

    } else if (cadastrar) {
      if (numeroPergunta == 1) {
        Serial.println("Qual o numero da órbita que deseja definir?");
      } else if (numeroPergunta == 2) {
        Serial.println("Qual o início da orbita?");
      } else if (numeroPergunta == 3) {
        Serial.println("Qual o fim da orbita?");
      } else if (numeroPergunta == 4) {
        Serial.println("Qual a cor da orbita?");
      }

    } else if (ativarPlaneta) {
      Serial.println("Qual o nome do planeta que deseja ativar?");
    } else {
      Serial.println("Qual o numero da orbita que deseja ativar?");
    }

    perguntaExibida = true;
  }
}

void processarMenu(String texto) {
  if (texto == "cadastrar orbita") {
    Serial.println(texto);
    cadastrar = true;
  } else if (texto == "ativar planeta") {
    Serial.println(texto);
    ativarPlaneta = true;
  } else if (texto == "ativar orbita") {
    Serial.println(texto);
    cadastrar = false;
  } else if (procuraConstelacao(texto) != -1) {
    return;
  } else {
    Serial.println("Inválido");
    perguntaExibida = false;
    return;
  }
  menuInicial = false;
  perguntaExibida = false;
}

void processarCadastro(String texto) {
  int numero = texto.toInt();

  if (numeroPergunta == 1 && numero >= 1 && numero <= 8 && texto == String(numero)) {
    Serial.println(texto);
    numeroOrbita = numero - 1;
    numeroPergunta++;
    perguntaExibida = false;

  } else if (numeroPergunta == 2 && numero >= 0 && numero < NUM_LEDS && texto == String(numero)) {
    Serial.println(texto);
    orbitas[numeroOrbita][0] = numero;
    numeroPergunta++;
    perguntaExibida = false;

  } else if (numeroPergunta == 3 && numero >= 0 && numero < NUM_LEDS && texto == String(numero)) {
    Serial.println(texto);
    orbitas[numeroOrbita][1] = numero;
    numeroPergunta++;
    perguntaExibida = false;

  } else if (numeroPergunta == 4 && (texto == "Red" || texto == "Green" || texto == "Blue" || texto == "Purple")) {

    Serial.println(texto);

    if (texto == "Red") {
      corOrbitas[numeroOrbita] = CRGB::Red;
    } else if (texto == "Green") {
      corOrbitas[numeroOrbita] = CRGB::Green;
    } else if (texto == "Blue") {
      corOrbitas[numeroOrbita] = CRGB::Blue;
    } else if (texto == "Purple") {
      corOrbitas[numeroOrbita] = CRGB::Purple;
    }

    salvarOrbitas();

    numeroPergunta = 1;
    perguntaExibida = false;
    menuInicial = true;
    cadastrar = false;
    etapa = 0;
  }
}

void processarAtivacao(String texto) {
  int numero = texto.toInt() - 1;

  if (numero >= 0 && numero < NUM_ORBITAS && texto == String(numero + 1)) {

    menuInicial = true;
    perguntaExibida = false;

    progresso[numero] = 0;
    orbitaAtiva[numero] = true;

  } else {
    processarPlaneta(texto);
  }
}

void processarPlaneta(String texto) {

  for (int i = 0; i < 8; i++) {

    if (texto == planetas[i].nome) {

      if (planetas[i].led < 0 || planetas[i].led >= NUM_LEDS) {
        Serial.println("Planeta sem LED definido");
        return;
      }

      leds[planetas[i].led] = planetas[i].cor;
      FastLED.show();

      planetaAceso[i] = true;      // anota que acendeu
      tempoPlaneta[i] = millis();  // e quando acendeu

      menuInicial = true;
      perguntaExibida = false;
      return;
    }
  }

  Serial.println("Planeta invalido");
  perguntaExibida = false;
}

void processarComando(String texto) {
  if (texto.startsWith("volume:")) {
    analogWrite(LED_VOZ, texto.substring(7).toInt());  // 7 = tamanho de "volume:"
    return;
  }

  int i = procuraConstelacao(texto);
  if (i != -1) {
    apontaPara(i);
    digitalWrite(laser, HIGH);
    laserLigado = 1;
    tempoAnt = millis();
  } else {
    processarAtivacao(texto);
  }
}

//EPROM
void salvarOrbitas() {
  EEPROM.put(sizeof(coordenadas), orbitas);
  EEPROM.put(sizeof(coordenadas) + sizeof(orbitas), corOrbitas);
}

void carregarOrbitas() {
  int orbitasLidas[NUM_ORBITAS][2];
  CRGB coresLidas[NUM_ORBITAS];

  EEPROM.get(sizeof(coordenadas), orbitasLidas);
  EEPROM.get(sizeof(coordenadas) + sizeof(orbitas), coresLidas);

  for (int i = 0; i < NUM_ORBITAS; i++) {
    int inicio = orbitasLidas[i][0];
    int fim = orbitasLidas[i][1];

    if (inicio < 0 || fim < inicio || fim >= NUM_LEDS) {
      Serial.println("Dados invalidos na EEPROM");
      return;
    }

    if (coresLidas[i] != CRGB::Red && coresLidas[i] != CRGB::Green && coresLidas[i] != CRGB::Blue && coresLidas[i] != CRGB::Purple) {
      Serial.println("Cor invalida na EEPROM");
      return;
    }
  }

  for (int i = 0; i < NUM_ORBITAS; i++) {
    orbitas[i][0] = orbitasLidas[i][0];
    orbitas[i][1] = orbitasLidas[i][1];
    corOrbitas[i] = coresLidas[i];
  }
}

void apertouBotao2() {
  Serial.println("gravar");

  // Clique a menos de 400 ms do anterior conta como sequência
  // se a pessoa clica 4x rapidinho ele entra no modo de mapear.
  if (millis() - ultimoClique < 400) {
    cliques++;
  } else {
    cliques = 1;
  }
  ultimoClique = millis();

  if (cliques == 4) {
    cliques = 0;
    modoMapear();
  }
}

void soltouBotao2() {
  Serial.println("parar");
}

void modoMapear() {
  Serial.println("Quer mapear constelacao ou cadastrar orbita?");
  perguntaInicial = true;
}

void guardaCoord() {
  if (etapa != 2) {
    return;
  }

  coordenadas[indiceConstelacao][0] = passoAtual;
  coordenadas[indiceConstelacao][1] = anguloVertical;
  EEPROM.put(endereco, coordenadas);

  Serial.println("POSICAO GUARDADA PARA " + String(nomes[indiceConstelacao]));

  etapa = 0;
}

void apontaPara(int i) {
  Serial.println("APONTANDO PARA " + String(nomes[i]));
  int destino = constrain(coordenadas[i][0], -LIMITE_GIRO, LIMITE_GIRO);  // coordenadas antigas na EEPROM podem estar fora do limite de enroscar
  motorPasso.step(destino - passoAtual);  //possivelmente trava o programa
  passoAtual = destino;
  anguloVertical = coordenadas[i][1];
  servo.write(anguloVertical);
}

int procuraConstelacao(String texto) {
  texto.toUpperCase();
  for (int i = 0; i < 9; i++) {
    if (strcmp(nomes[i], texto.c_str()) == 0) {
      return i;
    }
  }
  return -1;
}

String leTexto() {
  if (Serial.available() > 0) {
    String texto = Serial.readStringUntil('\n');
    texto.trim();
    return texto;
  }
  return "";
}


void tickDoEncoder() {
  encoder.tick();
}