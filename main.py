from requests import post
import whisper
import re
import unicodedata
from triggers import TRIGGERS

# MARK: - Whisper -

# primeira execução faz download, outras usa o modelo já baixado.
whisper_small = whisper.load_model("small")
whisper_result = whisper_small.transcribe("pergunta_sol.wav", language="pt")
texto = whisper_result["text"]
pergunta = texto.strip() # Remove os espaços que algumas vezes vêm
#pergunta = "Qual o diâmetro de marte?"

print(f"[DEBUG] Pergunta: { pergunta }")

# MARK: - Ollama -

url = "http://localhost:11434/api/generate"
prompt = (
    "Você é um robô astrônomo que explica fatos curiosos sobre o sistema solar e constelações para iniciantes. "
    "Responda ao usuário sobre constelações e planetas do sistema solar. "
    "A pergunta veio de um áudio transcrito automaticamente; ela pode ter "
    "palavras ou pontuação erradas. Interprete a intenção e responda direto, "
    "sem comentar a transcrição nem corrigi-la. Não elogie a pergunta. "
    "Responda em português, em no máximo 4 frases. "
    "Se não tiver certeza de algum fato, diga que não tem certeza.\n\n"
    "Pergunta: "
)

body = {
  "model": "gemma4:12b",
  "prompt": prompt + pergunta,
  "stream": False,
  "options": {"temperature": 0}
}

response = post(url, json=body)
response.raise_for_status()
data = response.json()
resposta = data["response"]


#print(f"[DEBUG] Resposta: { resposta }") # sem cor


# MARK: - Triggers -

def find_triggers(texto: str, pattern: re.Pattern) -> list[tuple[int, int, str]]:
    """Devolve (início, fim, planeta) de cada gatilho encontrado, em ordem."""
    global trigger_para_planeta
    texto_normalizado = normalizar(texto)
    encontrados = []

    # devolve Match ->
    #   * match.group() (texto capturado entre ())
    #   * match.start() int inclusivo
    #   * match.end()   int exclusivo
    for match in pattern.finditer(texto_normalizado):
        trigger = match.group(1)                 # ex: "planeta vermelho"
        planeta = trigger_para_planeta[trigger]  # ex: "marte"
        encontrados.append((match.start(), match.end(), planeta))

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
        saida.append(f"\033[38;5;{CORES[planeta]}m{texto[inicio:fim]}{RESET}") # a palavra colorida (inicio ao fim dela)
        ultimo = fim
    saida.append(texto[ultimo:]) # cola o resto do texto depois do ultimo colorido
    return "".join(saida)
    

# MARK: - Main -
def main():
    global trigger_para_planeta
    global CORES
    global RESET

    CORES = {
        "mercurio": 245,  # cinza
        "venus":    229,  # amarelo claro
        "terra":    33,   # azul
        "marte":    196,  # vermelho
        "jupiter":  208,  # laranja
        "saturno":  220,  # dourado
        "urano":    51,   # ciano
        "netuno":   19,   # azul escuro
    }
    RESET = "\033[0m"
    
    
    # Dicionário que devolve o planet baseado nas várias palavras trigger dele.
    # Exemplo: {"marte": "marte", "planeta vermelho": "marte", "terra": "terra", ...}
    trigger_para_planeta = {}
    for planeta, triggers in TRIGGERS.items(): # .items() devolve tupla (key, value) -> "marte": ["marte", "planeta vermelho"]
        for trigger in triggers:
            trigger_para_planeta[normalizar(trigger)] = planeta # coloca na ordem igual o exemplo acima


    # Ordena por tamanho, pois "planeta marte" precisa dar match antes de "marte" sozinho.
    triggers = sorted(trigger_para_planeta, key=len, reverse=True)

    # Junta na forma "planeta vermelho|marte|terra|..." (OR do regex)
    alternativas = "|".join(re.escape(t) for t in triggers)

    # \b - adiciona word boundary (para "marte" não match na palavra "martelo").
    # usada em finditer()
    pattern: re.Pattern = re.compile(rf"\b({alternativas})\b")

    print(f"[DEBUG] Resposta: {colorir(resposta, pattern)}")
    for inicio, fim, planeta in find_triggers(resposta, pattern):
        print(f"[DEBUG] {planeta} em {inicio}-{fim}: {resposta[inicio:fim]!r}")
        
        
# MARK: - Start -
if __name__ == "__main__":
    main()
