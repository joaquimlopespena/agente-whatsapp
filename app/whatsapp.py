import asyncio
import logging
import re
from urllib.parse import quote

import httpx

from app.config import NUMERO_RESPONSAVEL, WAHA_API_KEY, WAHA_URL

logger = logging.getLogger(__name__)


class ResponsavelIndisponivel(ValueError):
    pass


async def _consultar(rota: str, **params: str) -> dict:
    async with httpx.AsyncClient(timeout=10) as cliente:
        resposta = await cliente.get(
            f"{WAHA_URL}/api/{rota}", headers={"X-Api-Key": WAHA_API_KEY}, params=params
        )
        resposta.raise_for_status()
        dados = resposta.json()
        if not isinstance(dados, dict):
            raise ValueError("Resposta inválida do WAHA")
        return dados


async def id_responsavel(sessao: str) -> str:
    if NUMERO_RESPONSAVEL.endswith(("@lid", "@c.us")):
        return NUMERO_RESPONSAVEL
    telefone = re.sub(r"[+()\s-]", "", NUMERO_RESPONSAVEL)
    if not telefone.isdigit():
        raise ResponsavelIndisponivel("NUMERO_RESPONSAVEL ausente ou inválido")
    dados = await _consultar("contacts/check-exists", phone=telefone, session=sessao)
    chat_id = dados.get("chatId")
    if dados.get("numberExists") is False:
        raise ResponsavelIndisponivel("O WhatsApp não encontrou o número de NUMERO_RESPONSAVEL")
    if not isinstance(chat_id, str) or not chat_id:
        raise ResponsavelIndisponivel("O WAHA não retornou o chatId do responsável")
    return chat_id


async def numero_cliente(contato: str, sessao: str) -> str:
    if not contato.endswith("@lid"):
        return contato.removesuffix("@c.us")
    try:
        dados = await _consultar(f"{quote(sessao, safe='')}/lids/{quote(contato, safe='')}")
        numero = dados.get("pn")
        if isinstance(numero, str) and numero:
            return numero.removesuffix("@c.us")
    except (httpx.HTTPError, ValueError):
        logger.warning("Não foi possível consultar o telefone do cliente pelo LID")
    return contato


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
