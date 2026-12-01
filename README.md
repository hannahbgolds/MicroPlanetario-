# 🔭 Robô Astrônomo

Um robô que responde perguntas sobre o sistema solar **por voz**. Você aperta um botão, faz a pergunta, e ele responde falando, acendendo os planetas citados numa fita de LED e apontando para as constelações com um laser.

```
Pergunta  →  Whisper (voz → texto)  →  Ollama (resposta)  →  Piper (texto → voz)  →  🔊 + 💡 Arduino
```

Tudo roda localmente, sem precisar de internet depois da instalação.

## 📁 Organização

- `MicroPlanetario/codigo/`: código do Arduino (`MicroPlanetario.ino`) e do computador (`main.py`, `servidor.py`, `index.html`, banco de dados)
- `MicroPlanetario/eletronica/`: circuito (Fritzing) e foto da montagem

## 🔎 Do que você precisa

- Python 3
- [Ollama](https://ollama.com) instalado
- Arduino com o circuito montado (fita WS2812B, motor de passo, servo, laser, encoder e botões)
- Microfone e alto-falante no computador

## 📦 Instalação

**1. Instale as dependências Python e baixe a voz**

```bash
cd MicroPlanetario/codigo
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m piper.download_voices --data-dir vozes pt_BR-faber-medium
```

**2. Baixe o modelo do Ollama**

```bash
ollama pull gemma4:12b
```

Opcionalmente, baixe também `llama3.1:8b` e `llama3.2` para poder trocar de modelo pela página.

**3. Grave o código no Arduino**

Abra `MicroPlanetario/codigo/MicroPlanetario.ino` na Arduino IDE, instale as bibliotecas **FastLED**, **RotaryEncoder** e **GFButton** pelo gerenciador de bibliotecas, e faça o upload.

**4. Ajuste a porta serial**

No topo do `main.py`, troque `PORTA_ARDUINO` pela porta do seu Arduino (aparece na Arduino IDE em *Ferramentas → Porta*).

## 🖥️ Como usar

Com o Arduino conectado e o Ollama aberto, dentro de `MicroPlanetario/codigo`:

```bash
python main.py
```

Para acompanhar a pergunta e a resposta numa página (opcional), rode em outro terminal:

```bash
python servidor.py
```

e abra http://127.0.0.1:8000. Pela página também dá para trocar o modelo do Ollama; vale a partir da próxima pergunta.

**Segure o botão** enquanto faz a pergunta e **solte** quando terminar. O robô responde em voz alta (pelo som do computador), acende os planetas mencionados e aponta para as órbitas cadastradas.

> 💡 Clique **4 vezes rápido** no botão para entrar no modo de configuração (mapear constelações e cadastrar órbitas pelo Monitor Serial).
