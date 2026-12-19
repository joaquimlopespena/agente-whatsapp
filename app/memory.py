import os
from pathlib import Path
from urllib.parse import quote

from pydantic_ai.messages import (
    ModelMessage,
    ModelMessagesTypeAdapter,
    ModelRequest,
    UserPromptPart,
)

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


def pegar_historico(contato: str) -> list[ModelMessage]:
    try:
        dados = _arquivo(contato).read_bytes()
    except FileNotFoundError:
        return []
    return ModelMessagesTypeAdapter.validate_json(dados)


def salvar_historico(contato: str, mensagens: list[ModelMessage]) -> None:
    recentes = mensagens[-LIMITE_MENSAGENS:]
    for indice, mensagem in enumerate(recentes):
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
