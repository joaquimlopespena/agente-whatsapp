import asyncio
from collections import OrderedDict

from fastapi import FastAPI

from app.memory import esta_pausado
from app.midia import processar_audio, processar_imagem
from app.ritmo import enfileirar, receber_equipe

app = FastAPI()
_midias_recentes: OrderedDict[tuple[str, str, str], None] = OrderedDict()


@app.post("/webhook")
async def webhook(evento: dict) -> dict:
    mensagem = evento.get("payload")
    if evento.get("event") != "message.any" or not isinstance(mensagem, dict):
        return {"ok": True}

    sessao = evento.get("session") or "default"
    enviada = mensagem.get("fromMe")
    contato = mensagem.get("to" if enviada else "from")
    if (
        not isinstance(sessao, str)
        or not isinstance(contato, str)
        or not contato.strip()
        or contato.endswith(("@g.us", "@broadcast", "@newsletter"))
    ):
        return {"ok": True}

    if enviada:
        if mensagem.get("source") != "app":
            return {"ok": True}
        texto = mensagem.get("body") or mensagem.get("caption")
        texto = texto.strip() if isinstance(texto, str) else ""
        if mensagem.get("hasMedia"):
            texto = f"[mídia] {texto}".strip()
        if texto:
            await receber_equipe(contato, texto, sessao)
        return {"ok": True}

    if mensagem.get("hasMedia"):
        midia = mensagem.get("media")
        if not isinstance(midia, dict):
            midia = {}
        formato = midia.get("mimetype")
        url = midia.get("url")
        if not (
            isinstance(formato, str) and formato.lower().startswith(("audio/", "image/"))
            and isinstance(url, str) and url.strip()
        ):
            if esta_pausado(contato):
                legenda = mensagem.get("body") or mensagem.get("caption") or ""
                enfileirar(contato, f"[mídia do cliente] {legenda}".strip(), sessao)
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
