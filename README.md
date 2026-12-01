# 🔭 Robô Astrônomo

Um robô que responde perguntas sobre o sistema solar **por voz**. Você aperta um botão, faz a pergunta, e ele responde falando, acendendo os planetas citados numa fita de LED e apontando para as constelações com um laser.

```
Pergunta  →  Whisper (voz → texto)  →  Ollama (resposta)  →  Piper (texto → voz)  →  🔊 + 💡 Arduino
```

Tudo roda localmente, sem precisar de internet depois da instalação.

## 🔎 Do que você precisa

- Python 3
- [Ollama](https://ollama.com) instalado
- Arduino com o circuito montado (fita WS2812B, motor de passo, servo, laser, encoder e botões)
- Microfone e alto-falante no computador

## 📦 Instalação

**1. Instale as dependências Python e baixe a voz**

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m piper.download_voices --data-dir vozes pt_BR-faber-medium
```

**2. Baixe o modelo do Ollama**

```bash
ollama pull gemma4:12b
```

**3. Grave o código no Arduino**

Abra `arduino.ino` na Arduino IDE, instale as bibliotecas **FastLED**, **RotaryEncoder** e **GFButton** pelo gerenciador de bibliotecas, e faça o upload.

**4. Ajuste a porta serial**

No topo do `main.py`, troque `PORTA_ARDUINO` pela porta do seu Arduino (aparece na Arduino IDE em *Ferramentas → Porta*).

## 🖥️ Como usar

Com o Arduino conectado e o Ollama aberto:

```bash
python main.py
```

**Segure o botão** enquanto faz a pergunta e **solte** quando terminar. O robô responde em voz alta (pelo som do computador), acende os planetas mencionados e aponta para as órbitas cadastradas.

> 💡 Clique **4 vezes rápido** no botão para entrar no modo de configuração (mapear constelações e cadastrar órbitas pelo Monitor Serial).
