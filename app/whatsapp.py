import asyncio
import logging

import httpx

from app.config import WAHA_API_KEY, WAHA_URL

logger = logging.getLogger(__name__)


async def _post(rota: str, chat_id: str, sessao: str, **dados: str) -> None:
    async with httpx.AsyncClient(timeout=30) as cliente:
        resposta = await cliente.post(
            f"{WAHA_URL}/api/{rota}",
            headers={"X-Api-Key": WAHA_API_KEY},
            json={"session": sessao, "chatId": chat_id, **dados},
        )
        resposta.raise_for_status()


async def _sinalizar(rota: str, chat_id: str, sessao: str) -> None:
    try:
        async with asyncio.timeout(1):
            await _post(rota, chat_id, sessao)
    except TimeoutError:
        logger.warning("WAHA não respondeu a %s em 1 segundo", rota)
    except httpx.HTTPError as erro:
        logger.warning("Falha no WAHA em %s: %s", rota, erro)


async def marcar_como_lida(chat_id: str, sessao: str = "default") -> None:
    await _sinalizar("sendSeen", chat_id, sessao)


async def comecar_digitando(chat_id: str, sessao: str = "default") -> None:
    await _sinalizar("startTyping", chat_id, sessao)


async def parar_digitando(chat_id: str, sessao: str = "default") -> None:
    await _sinalizar("stopTyping", chat_id, sessao)


async def enviar_mensagem(chat_id: str, texto: str, sessao: str = "default") -> None:
    await _post("sendText", chat_id, sessao, text=texto)
