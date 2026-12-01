from requests import get, post, RequestException
import whisper
import re
import unicodedata
import sqlite3
import sounddevice as recorder
import numpy as np
from piper import PiperVoice
import functools
from threading import Timer
import serial
import time
import threading


# [DEBUG] Pergunta: Para quais planetas e satélites os seres humanos já mandaram alguma sonda?

# MARK: - Globais -

SAMPLE_RATE = 16000
DURACAO_MAXIMA_GRAVACAO = 30 # segundos; para sozinho se o "parar" nunca chegar
DURACAO_MINIMA_GRAVACAO = 0.5 # segundos; menos que isso é clique rápido, não pergunta
PORTA_ARDUINO = "/dev/tty.usbmodem21201"
COMANDO_GRAVAR = "gravar" # comandos que o arduino envia pela serial
COMANDO_PARAR = "parar"
JANELA_VOLUME = 0.05 # segundos; de quanto em quanto tempo o volume é enviado (20x por segundo)

SERVIDOR_URL = "http://127.0.0.1:8000" # servidor.py, a página de acompanhamento
SERVIDOR_TIMEOUT = 0.3 # segundos; servidor lento ou fora do ar não pode travar o robô

OLLAMA_URL = "http://localhost:11434/api/generate"
OLLAMA_MODELO = "gemma4:12b" # inicial; trocado pela página via atualizar_modelo()
PROMPT = (
    "Você é um robô astrônomo que explica fatos curiosos sobre o sistema solar e constelações para iniciantes. "
    "Responda ao usuário sobre constelações e planetas do sistema solar. "
    "A pergunta veio de um áudio transcrito automaticamente; ela pode ter "
    "palavras ou pontuação erradas. Interprete a intenção e responda direto, "
    "sem comentar a transcrição nem corrigi-la. Não elogie a pergunta. "
    "Responda em português, em no máximo 4 frases. "
    "Se não tiver certeza de algum fato, diga que não tem certeza.\n\n"
    "Pergunta: "
)

# mover as cores para o BD
CORES = {
    "mercurio": 245,  # cinza
    "venus":    229,  # amarelo claro
    "terra":    33,   # azul
    "marte":    196,  # vermelho
    "jupiter":  208,  # laranja
    "saturno":  220,  # dourado
    "urano":    51,   # ciano
    "netuno":   19,   # azul escuro
    "sistema solar": 245,  # cinza
    # órbitas (mesma cor do planeta)
    "1": 245, "2": 229, "3": 33, "4": 196,
    "5": 208, "6": 220, "7": 51, "8": 19,
}
RESET = "\033[0m"

# Alvo especial do banco: triggers como "sua órbita" viram o número da órbita do último planeta citado.
ORBITA_ANTERIOR = "orbita anterior"

# Inicializados na main()
arduino: serial.Serial | None = None
voz: PiperVoice | None = None
whisper_small = None
get_trigger: dict[str, str] = {}
get_orbitas: dict[str, int] = {} # ex: {"marte": 4}

# Sinal entre a thread de leitura da serial e a main(): "set" quando chega o comando gravar.
pedido_gravacao = threading.Event()
# "set" quando chega o comando parar.
pedido_parar = threading.Event()

# Os timers das tags e a thread do volume escrevem na serial ao mesmo tempo;
# o lock garante que uma linha não se misture com a outra.
lock_serial = threading.Lock()


# MARK: - Whisper -

def gravar_audio() -> np.ndarray:
    """Grava do microfone até chegar o comando parar (ou até DURACAO_MAXIMA_GRAVACAO)."""
    pedacos = []

    # O sounddevice chama esta função sozinho, numa thread dele, a cada pedacinho de áudio captado.
    def guardar_pedaco(indata, frames, tempo, status):
        pedacos.append(indata.copy()) # copy(): o sounddevice reaproveita o buffer de indata

    pedido_parar.clear() # descarta um "parar" antigo que tenha chegado antes do gravar
    print(f"[DEBUG] Gravando... (envie '{COMANDO_PARAR}' para terminar)")

    # Enquanto estiver dentro do "with", o microfone fica aberto chamando guardar_pedaco().
    with recorder.InputStream(samplerate=SAMPLE_RATE, channels=1, dtype="float32", callback=guardar_pedaco):
        chegou_parar = pedido_parar.wait(timeout=DURACAO_MAXIMA_GRAVACAO) # bloqueia até o "parar"

    if not chegou_parar:
        print(f"[DEBUG] Limite de {DURACAO_MAXIMA_GRAVACAO}s atingido, parando a gravação.")
    print("[DEBUG] Gravação terminada.")

    if not pedacos:
        return np.zeros(0, dtype=np.float32)
    return np.concatenate(pedacos).flatten() # junta os pedaços; (N, 1) -> (N, )

def transcrever(audio: np.ndarray) -> str:
    whisper_result = whisper_small.transcribe(audio, language="pt")
    return whisper_result["text"].strip() # Remove os espaços que algumas vezes vêm


# MARK: - Ollama -

def perguntar_ollama(pergunta: str) -> str:
    body = {
      "model": OLLAMA_MODELO,
      "prompt": PROMPT + pergunta,
      "stream": False,
      "think": False,
      "options": {"temperature": 0}
    }
    response = post(OLLAMA_URL, json=body)
    response.raise_for_status()
    return response.json()["response"]


# MARK: - Servidor -

def avisar_servidor(status: str, pergunta: str = "", resposta: str = "") -> None:
    """Manda o estado para a página (servidor.py). Se o servidor estiver fora, o robô segue normal."""
    body = {"status": status, "pergunta": pergunta, "resposta": resposta}
    try:
        response = post(f"{SERVIDOR_URL}/estado", json=body, timeout=SERVIDOR_TIMEOUT)
    except RequestException:
        print("[SERVIDOR] fora do ar, seguindo sem a página.")
        return
    if not response.ok: # ex: 400 por status digitado errado
        print(f"[SERVIDOR] erro {response.status_code}: {response.text.strip()}")


def atualizar_modelo() -> None:
    """Pega no servidor o modelo escolhido na página. Se o servidor estiver fora, mantém o atual."""
    global OLLAMA_MODELO
    try:
        response = get(f"{SERVIDOR_URL}/modelo", timeout=SERVIDOR_TIMEOUT)
        response.raise_for_status()
        modelo = response.json()["modelo"]
    except (RequestException, ValueError, KeyError): # ValueError: JSON quebrado
        return
    if modelo != OLLAMA_MODELO:
        print(f"[SERVIDOR] modelo trocado: {OLLAMA_MODELO} -> {modelo}")
        OLLAMA_MODELO = modelo


# MARK: - Triggers -

@functools.cache
def find_triggers(texto: str, pattern: re.Pattern) -> list[tuple[int, int, str]]:
    """Devolve (início, fim, planeta_ou_orbita) de cada gatilho encontrado, em ordem."""
    global get_trigger
    texto_normalizado = normalizar(texto)
    encontrados = []
    ultimo_planeta = None # último planeta citado, para resolver "sua órbita"

    # devolve Match ->
    #   * match.group() (texto capturado entre ())
    #   * match.start() int inclusivo
    #   * match.end()   int exclusivo
    for match in pattern.finditer(texto_normalizado):
        trigger = match.group(1)                           # ex: "planeta vermelho"
        planeta_ou_orbita = get_trigger[trigger]  # ex: "marte"

        if planeta_ou_orbita == ORBITA_ANTERIOR: # ex: "sua órbita"
            if ultimo_planeta is None:
                continue # nenhum planeta citado antes ignora
            planeta_ou_orbita = str(get_orbitas[ultimo_planeta]) # "marte" -> "4"
        elif planeta_ou_orbita in get_orbitas:
            ultimo_planeta = planeta_ou_orbita

        encontrados.append((match.start(), match.end(), planeta_ou_orbita))

    return encontrados



def normalizar(texto: str) -> str:
    """Transforma o texto em minúsculo e sem acento."""
    saida = []
    for c in texto: # para cada letra
        base = unicodedata.normalize("NFD", c)[0]  # "ê" -> "e + ˆ" --> [0] -> "e"
        saida.append(base.lower())
    return "".join(saida)
   
# Paleta ANSI de 256 cores:
# "\033[38;5;<n>m" muda a cor do texto, "\033[0m" volta ao normal.
def colorir(texto: str, pattern: re.Pattern) -> str:
    global CORES
    global RESET
    
    saida = []
    ultimo = 0
    for inicio, fim, planeta in find_triggers(texto, pattern): # ex: 10 25 marte
        saida.append(texto[ultimo:inicio]) # do início ou ultimo colorido até o inicio do a colorir
        asciicor = CORES.get(planeta, 245) # cor do planeta ou padrão 245 para constelação
        saida.append(f"\033[38;5;{asciicor}m{texto[inicio:fim]}{RESET}") # a palavra colorida (inicio ao fim dela)
        ultimo = fim
    saida.append(texto[ultimo:]) # cola o resto do texto depois do ultimo colorido
    return "".join(saida)
    
def split(texto: str, pattern: re.Pattern) -> tuple[list[str], list[str]]:
    textos = []
    tags = []
    ultimo = 0
    for inicio, fim, planeta in find_triggers(texto, pattern): # ex: 10 25 marte
        textos.append(texto[ultimo:inicio] + planeta)
        tags.append(planeta)
        ultimo = fim
    textos.append(texto[ultimo:]) # resto do texto depois do último trigger, fora do loop
    return (textos, tags)


# MARK: - Piper -

def sintetizar(texto: str) -> tuple[np.ndarray, list[float]]:
    """Gera o áudio e devolve o segundo em que cada palavra falada começa."""
    pedacos = []
    inicios = []
    inicio_da_frase = 0 # em amostras, desde o começo do áudio

    # synthesize() devolve pedaços (um por frase); junta tudo num array só.
    for chunk in voz.synthesize(texto, include_alignments=True):
        pedacos.append(chunk.audio_int16_array)

        # Guarda o momento onde cada palavra começa a ser falada
        # Se for uma palavra nova, guarda o tempo do 1º fonema dela.
        # Ex: "O Sol" -> ^ ʊ " " s ˈ ɔ w " "
        #
        # | Fonema | palavra_nova antes | O que acontece                       |
        # |--------|--------------------|--------------------------------------|
        # | ^      | True               | ignorado (início da frase)           |
        # | ʊ      | True               | guarda o tempo ("O"), vira False     |
        # | " "    | False              | vira True (próxima é palavra nova)   |
        # | s      | True               | guarda o tempo ("Sol"), vira False   |
        # | ˈ      | False              | não guarda                           |
        # | ɔ      | False              | não guarda                           |
        # | w      | False              | não guarda                           |
        # | " "    | False              | vira True                            |
        #
        # inicios = [tempo de "O", tempo de "Sol"]
        samples = inicio_da_frase
        palavra_nova = True
        for alinhamento in chunk.phoneme_alignments or []: # None se o Piper deu ruim
            if alinhamento.phoneme == " ": # espaço separa
                palavra_nova = True
            elif alinhamento.phoneme not in ("^", "$") and palavra_nova: # ^ e $ marcam início/fim da frase
                inicios.append(samples / voz.config.sample_rate) # samples até agora / sample rate
                palavra_nova = False
            samples += alinhamento.num_samples # ex: fonema "s" ocupa 1200 samples

        inicio_da_frase += len(chunk.audio_int16_array)

    return np.concatenate(pedacos), inicios
    
def printsend(planeta, pattern):

    # para debug
    print(f"[SERIAL] Tag: {colorir(planeta, pattern)}")

    # para o arduino
    enviar_serial(planeta)


def enviar_serial(linha: str) -> None:
    """Escreve uma linha na serial, uma thread por vez."""
    with lock_serial:
        arduino.write(f"{linha}\n".encode('utf-8'))


def calcular_volumes(audio: np.ndarray, sample_rate: int) -> list[int]:
    """Divide o áudio em janelas de JANELA_VOLUME segundos e devolve o volume (0-255) de cada uma."""
    tamanho = int(JANELA_VOLUME * sample_rate) # amostras por janela, ex: 0.05 * 22050 = 1102
    amplitude = np.abs(audio.astype(np.float32)) # int16 -> float, e tira o sinal (-300 e 300 são o mesmo volume)

    medias = []
    for inicio in range(0, len(amplitude), tamanho):
        janela = amplitude[inicio:inicio + tamanho]
        medias.append(janela.mean())

    maior = max(medias, default=0)
    if maior == 0: # áudio todo em silêncio
        return [0] * len(medias)

    # A janela mais alta da fala vira 255, o resto fica proporcional.
    return [int(media / maior * 255) for media in medias]


def enviar_volumes(volumes: list[int]) -> None:
    """Manda "volume: N" a cada JANELA_VOLUME segundos, acompanhando o áudio que está tocando."""
    comeco = time.perf_counter()
    for i, volume in enumerate(volumes):
        # Espera até o momento exato da janela i. Usar o relógio (e não só sleep fixo)
        # evita que pequenos atrasos se acumulem e o volume fique fora de sincronia.
        espera = comeco + i * JANELA_VOLUME - time.perf_counter()
        if espera > 0:
            time.sleep(espera)
        enviar_serial(f"volume: {volume}")


def falar(texto: str, pattern: re.Pattern) -> None:
    """Fala e envia na serial as tags (via timers) e o volume (via uma thread)."""
    audio, inicios = sintetizar(texto)
    eventos = tempos_dos_triggers(texto, inicios, pattern)
    volumes = calcular_volumes(audio, voz.config.sample_rate)

    recorder.play(audio, samplerate=voz.config.sample_rate) # não bloqueia: toca em segundo plano

    # Uma thread só para o volume, começando junto com o áudio.
    thread_volume = threading.Thread(target=enviar_volumes, args=(volumes,), daemon=True)
    thread_volume.start()

    # Agenda um monte de disparos via timer "segundo" segundos depois de começar a tocar.
    for segundo, planeta in eventos:
        Timer(segundo, printsend, args=(planeta, pattern)).start()

    recorder.wait() # espera acabar de falar
    thread_volume.join() # garante que a thread do volume terminou
    enviar_serial("volume: 0") # robô "fecha a boca" no fim

def contar_palavras_faladas(texto: str) -> int:
    """Quantas palavras o Piper fala para o texto. Ex: "109 vezes" -> "cento e nove vezes" -> 4."""
    # phonemize() devolve uma lista de frases, e cada frase é uma lista de fonemas.
    # Ex: [["s", "ɛ", "̃", "t", "u", " ", "i", " ", "n", "ɔ", "v", "i", ...], [...]]
    total = 0
    for fonemas_da_frase in voz.phonemize(texto):
        frase_fonetica = "".join(fonemas_da_frase) # ex: "sẽtu i nɔvi vezis"
        palavras = frase_fonetica.split()          # não contamos os espaços
        total += len(palavras)
    return total

def tempos_dos_triggers(texto: str, inicios: list[float], pattern: re.Pattern) -> list[tuple[float, str]]:
    """Devolve (segundo, planeta) de cada trigger, usando os inicios devolvidos por sintetizar()."""
    eventos = []
    for inicio, fim, planeta in find_triggers(texto, pattern): # ex: 10 25 marte
        # o trigger é a próxima palavra falada depois de tudo que vem antes dele
        i = contar_palavras_faladas(texto[:inicio])
        if i < len(inicios):
            eventos.append((inicios[i], planeta))
    return eventos


def ler_arduino():
    while True:
        if arduino.in_waiting > 0: # in_waiting: Esta função verifica se há bytes disponíveis no buffer antes de tentar ler, evitando que o método readline() trave o seu código.
            # Lê a linha, decodifica e remove espaços/quebras de linha
            mensagem = arduino.readline().decode('utf-8', errors='ignore').strip()
            print(f"[ARDUINO]: {mensagem}")
            if mensagem.lower() == COMANDO_GRAVAR:
                pedido_gravacao.set() # acorda a main() para começar a gravar
            elif mensagem.lower() == COMANDO_PARAR:
                pedido_parar.set() # faz gravar_audio() fechar o microfone
        time.sleep(0.01) # para não sobrecarregar a CPU


# MARK: - Main -
def main():
    global arduino
    global voz
    global whisper_small

    arduino = serial.Serial(port=PORTA_ARDUINO, baudrate=9600, timeout=1)

    # primeira execução faz download, outras usa o modelo já baixado.
    whisper_small = whisper.load_model("small")

    # Baixar voz: python -m piper.download_voices --data-dir vozes pt_BR-faber-medium
    # include_alignments=True: quantos samples de áudio / fonema, (usa onnx).
    voz = PiperVoice.load("vozes/pt_BR-faber-medium.onnx", include_alignments=True)

    # Dicionário que devolve o planet baseado nas várias palavras trigger dele.
    # Exemplo: {"marte": "marte", "planeta vermelho": "marte", "terra": "terra", ...}
    # Os triggers vêm do banco (cadastrados via banco.py).
    get_trigger.clear()
    with sqlite3.connect("banco.db") as conexao:
        linhas = conexao.execute('SELECT "trigger", nome_planeta_constelacao FROM triggers')
        for trigger, planeta in linhas: # cada linha é uma tupla -> ("planeta vermelho", "marte")
            get_trigger[normalizar(trigger)] = planeta # coloca na ordem igual o exemplo acima

        # Número da órbita de cada planeta, ex: {"marte": 4}. Usado para resolver "sua órbita".
        get_orbitas.clear()
        linhas = conexao.execute("SELECT nome, numero_orbita FROM planeta_constelacao WHERE numero_orbita IS NOT NULL")
        for planeta, numero in linhas:
            get_orbitas[planeta] = numero


    # Ordena por tamanho, pois "planeta marte" precisa dar match antes de "marte" sozinho.
    triggers = sorted(get_trigger, key=len, reverse=True)

    # Junta na forma "planeta vermelho|marte|terra|..." (OR do regex)
    alternativas = "|".join(re.escape(t) for t in triggers)

    # \b - adiciona word boundary (para "marte" não match na palavra "martelo").
    # usada em finditer()
    pattern: re.Pattern = re.compile(rf"\b({alternativas})\b")

    # daemon=True: a thread de leitura é encerrada automaticamente quando o programa principal terminar.
    thread_leitura = threading.Thread(target=ler_arduino, daemon=True)
    thread_leitura.start()

    try:
        while True:
            # Toda volta do loop passa aqui (fim da fala, gravação curta, erro do Ollama...)
            # e o servidor limpa as caixas da página.
            avisar_servidor("espera")
            print(f"[DEBUG] Aguardando comando '{COMANDO_GRAVAR}' do arduino...")
            # bloqueia até a thread de leitura receber "gravar".
            # timeout: no macOS um wait() sem timeout não é interrompido pelo Ctrl+C.
            while not pedido_gravacao.wait(timeout=0.1):
                pass

            avisar_servidor("gravando")
            audio = gravar_audio()
            if len(audio) < DURACAO_MINIMA_GRAVACAO * SAMPLE_RATE:
                print("[DEBUG] Gravação curta demais, ignorando.")
                pergunta = "" # cai no "if not pergunta" abaixo, sem chamar o Whisper
            else:
                avisar_servidor("respondendo") # já não está gravando; o Whisper está transcrevendo
                pergunta = transcrever(audio)
            print(f"[DEBUG] Pergunta: {pergunta}")

            if not pergunta:
                print("[DEBUG] Não deu pra entender nada, esperando o comando gravar de novo.")
            else:
                avisar_servidor("respondendo", pergunta) # mostra a pergunta enquanto o Ollama pensa
                atualizar_modelo() # pega o modelo escolhido na página
                try:
                    resposta = perguntar_ollama(pergunta)
                except Exception as erro: # ex: Ollama fora do ar -> não derruba o loop
                    print(f"[ERRO] Ollama: {erro}")
                else:
                    print(f"[DEBUG] Resposta: {colorir(resposta, pattern)}")
                    for inicio, fim, planeta in find_triggers(resposta, pattern):
                        print(f"[DEBUG] {planeta} em {inicio}-{fim}: {resposta[inicio:fim]!r}")

                    avisar_servidor("respondendo", pergunta, resposta)
                    # texto sem cor, para os códigos ANSI não irem para a voz
                    falar(resposta, pattern)

            # Limpa só no fim: comandos "gravar" que chegarem durante a fala são ignorados.
            pedido_gravacao.clear()
    except KeyboardInterrupt:
        print("\n[DEBUG] Encerrando...")
    finally:
        arduino.close()

# MARK: - Start -
if __name__ == "__main__":
    main()
