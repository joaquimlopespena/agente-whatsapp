import os
import re
from pathlib import Path
from time import time
from urllib.parse import quote

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    ModelResponse,
    TextPart,
    UserPromptPart,
)

from app.config import PAUSA_MINUTOS

MARCA_EQUIPE = "[atendente humano]"
LIMITE_MENSAGENS = 20
PASTA_HISTORICO = Path(__file__).resolve().parent.parent / "historico"


def _arquivo(contato: str) -> Path:
    nome = "".join(
        quote(c, safe="") if c in '<>:"/\\|?*%' or ord(c) < 32 else c
        for c in contato
    )
    if hasattr(os.path, "isreserved"):
        reservado = os.path.isreserved(f"{nome}.json")
    else:
        reservado = Path(f"{nome}.json").is_reserved()
    if reservado:
        nome = f"%{nome}"
    return PASTA_HISTORICO / f"{nome}.json"


def pausar(contato: str) -> None:
    PASTA_HISTORICO.mkdir(exist_ok=True)
    _arquivo(contato).with_suffix(".pausa").touch()


def esta_pausado(contato: str) -> bool:
    pausa = _arquivo(contato).with_suffix(".pausa")
    try:
        ultima_atividade = pausa.stat().st_mtime
    except FileNotFoundError:
        return False
    if time() - ultima_atividade >= PAUSA_MINUTOS * 60:
        pausa.unlink(missing_ok=True)
        return False
    return True


def registrar_equipe(contato: str, texto: str) -> None:
    texto = texto.strip()
    if re.fullmatch(r"👍\ufe0f?[🏻-🏿]?", texto):
        _arquivo(contato).with_suffix(".pausa").unlink(missing_ok=True)
        return
    pausar(contato)
    historico = pegar_historico(contato)
    historico.append(ModelResponse(parts=[TextPart(f"{MARCA_EQUIPE} {texto}")]))
    salvar_historico(contato, historico)


def registrar_se_pausado(contato: str, mensagens: list[str]) -> bool:
    if not esta_pausado(contato):
        return False
    registrar_cliente(contato, mensagens)
    return True


def registrar_cliente(contato: str, mensagens: list[str]) -> None:
    historico = pegar_historico(contato)
    for texto in mensagens:
        historico.append(ModelRequest(parts=[UserPromptPart(texto or "[mídia não processada]")]))
    salvar_historico(contato, historico)


def pegar_historico(contato: str) -> list[ModelMessage]:
    try:
        dados = _arquivo(contato).read_bytes()
    except FileNotFoundError:
        return []
    return ModelMessagesTypeAdapter.validate_json(dados)


def salvar_historico(contato: str, mensagens: list[ModelMessage]) -> None:
    recentes = mensagens[-LIMITE_MENSAGENS:]
    for indice, mensagem in enumerate(recentes):
        if isinstance(mensagem, ModelResponse) and any(
            isinstance(parte, TextPart) and parte.content.startswith(MARCA_EQUIPE)
            for parte in mensagem.parts
        ):
            recentes = recentes[indice:]
            break
        if isinstance(mensagem, ModelRequest) and any(
            isinstance(parte, UserPromptPart) for parte in mensagem.parts
        ):
            recentes = recentes[indice:]
            break
    else:
        recentes = []

    PASTA_HISTORICO.mkdir(exist_ok=True)
    arquivo = _arquivo(contato)
    temporario = arquivo.with_suffix(".tmp")
    temporario.write_bytes(ModelMessagesTypeAdapter.dump_json(recentes))
    temporario.replace(arquivo)
