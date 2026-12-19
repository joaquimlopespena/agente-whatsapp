import asyncio
from collections import OrderedDict

from fastapi import FastAPI

from app.midia import processar_audio, processar_imagem
from app.ritmo import enfileirar

app = FastAPI()
_midias_recentes: OrderedDict[tuple[str, str, str], None] = OrderedDict()


@app.post("/webhook")
async def webhook(evento: dict) -> dict:
    mensagem = evento.get("payload")
    if evento.get("event") != "message" or not isinstance(mensagem, dict):
        return {"ok": True}

    sessao = evento.get("session") or "default"
    contato = mensagem.get("from")
    if (
        not isinstance(sessao, str)
        or mensagem.get("fromMe")
        or not isinstance(contato, str)
        or not contato.strip()
        or contato.endswith("@g.us")
        or contato == "status@broadcast"
    ):
        return {"ok": True}

    if mensagem.get("hasMedia"):
        midia = mensagem.get("media")
        if not isinstance(midia, dict):
            return {"ok": True}
        formato = midia.get("mimetype")
        url = midia.get("url")
        if not (
            isinstance(formato, str) and formato.lower().startswith(("audio/", "image/"))
            and isinstance(url, str) and url.strip()
        ):
            return {"ok": True}

        # Reserva o ID antes do download para bloquear também reentregas simultâneas.
        chave = (sessao, contato, str(mensagem.get("id") or url))
        if chave in _midias_recentes:
            return {"ok": True}
        _midias_recentes[chave] = None
        if len(_midias_recentes) > 2048:
            _midias_recentes.popitem(last=False)

        if formato.lower().startswith("image/"):
            legenda = mensagem.get("body") or mensagem.get("caption")
            processamento = processar_imagem(url, legenda.strip() if isinstance(legenda, str) else "")
        else:
            processamento = processar_audio(url, formato)
        enfileirar(contato, asyncio.create_task(processamento), sessao)
    else:
        texto = mensagem.get("body")
        if isinstance(texto, str) and texto.strip():
            enfileirar(contato, texto.strip(), sessao)
    return {"ok": True}
