"""Servidor da página de acompanhamento do robô.

O main.py manda o estado (POST /estado) e a página busca (GET /estado).

JSON (sempre os 3 campos):
    {"status": "espera" | "gravando" | "respondendo", "pergunta": "...", "resposta": "..."}

A página escolhe o modelo do Ollama (POST /modelo) e o main.py busca (GET /modelo):
    {"modelo": "gemma4:12b"}

Rodar: python servidor.py  ->  abrir http://127.0.0.1:8000
"""

import threading

from flask import Flask, jsonify, request, send_file

# MARK: - Globais -

HOST = "127.0.0.1" # só este mac acessa a página
PORTA = 8000       # a 5000 é usada pelo AirPlay Receiver do macOS

STATUS_VALIDOS = {"espera", "gravando", "respondendo"}
CAMPOS = {"status", "pergunta", "resposta"}

# Modelos do Ollama que a página deixa escolher (o primeiro é o inicial).
MODELOS = ["gemma4:12b", "llama3.1:8b", "llama3.2:latest"]

app = Flask(__name__)

# O Flask atende cada requisição numa thread própria; o lock evita que um GET
# leia o estado no meio de um POST.
lock_estado = threading.Lock()
estado = {"status": "espera", "pergunta": "", "resposta": ""}
modelo = MODELOS[0] # escolhido na página; o main.py busca antes de cada pergunta


# MARK: - Rotas -

@app.get("/")
def pagina():
    return send_file("index.html")


@app.get("/estado")
def get_estado():
    with lock_estado:
        return jsonify(estado)


@app.post("/estado")
def post_estado():
    novo = request.get_json(silent=True) # silent: JSON quebrado vira None em vez de exceção

    erro = validar(novo)
    if erro:
        return jsonify(erro=erro), 400

    if novo["status"] == "espera": # em espera as caixas ficam vazias
        novo["pergunta"] = ""
        novo["resposta"] = ""

    with lock_estado:
        estado.update(novo)
    return "", 204


@app.get("/modelo")
def get_modelo():
    with lock_estado:
        return jsonify(modelo=modelo, opcoes=MODELOS)


@app.post("/modelo")
def post_modelo():
    global modelo
    novo = request.get_json(silent=True) # {"modelo": "llama3.1:8b"}

    if not isinstance(novo, dict) or novo.get("modelo") not in MODELOS:
        return jsonify(erro=f"modelo inválido, use um de {MODELOS}"), 400

    with lock_estado:
        modelo = novo["modelo"]
    return "", 204


# MARK: - Validação -

def validar(novo) -> str | None:
    """Devolve a mensagem de erro, ou None se o JSON está certo."""
    if not isinstance(novo, dict):
        return "o corpo precisa ser um objeto JSON"

    if novo.keys() != CAMPOS: # faltando ou sobrando (ex: "respota") é erro
        return f"campos esperados: {sorted(CAMPOS)}, recebidos: {sorted(novo)}"

    if novo["status"] not in STATUS_VALIDOS:
        return f"status inválido: {novo['status']!r}, use um de {sorted(STATUS_VALIDOS)}"

    for campo in ("pergunta", "resposta"):
        if not isinstance(novo[campo], str):
            return f"{campo} precisa ser texto (use \"\" para nada)"

    return None


# MARK: - Start -
if __name__ == "__main__":
    app.run(host=HOST, port=PORTA)
