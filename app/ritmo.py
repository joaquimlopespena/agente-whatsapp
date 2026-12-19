import asyncio
import logging
import re
from contextlib import asynccontextmanager
from time import monotonic
from weakref import WeakValueDictionary

from markdown_it import MarkdownIt
from markdown_it.token import Token

from app.agent import agent
from app.config import BUFFER_SEGUNDOS
from app.memory import pegar_historico, salvar_historico
from app.whatsapp import (
    comecar_digitando,
    enviar_mensagem,
    marcar_como_lida,
    parar_digitando,
)

logger = logging.getLogger(__name__)
Mensagem = str | asyncio.Task[str]
_pendentes: dict[tuple[str, str], tuple[list[Mensagem], asyncio.TimerHandle]] = {}
_travas: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
_tarefas: set[asyncio.Task] = set()
_markdown = MarkdownIt().enable(["strikethrough", "table"])


def _texto_simples(tokens: list[Token]) -> str:
    partes = []
    for token in tokens:
        if token.children:
            partes.append(_texto_simples(token.children))
        elif token.type in {"text", "code_inline", "code_block", "fence"}:
            partes.append(token.content)
        elif token.type == "html_block":
            partes.append(re.sub(r"<[^>]+>", " ", token.content))
        elif token.block or token.type in {"softbreak", "hardbreak"}:
            partes.append(" ")
    return "".join(partes)


def dividir_mensagens(texto: str) -> list[str]:
    mensagens = []
    for bloco in re.split(r"\n\s*\n", texto):
        limpo = _texto_simples(_markdown.parse(bloco)).replace("*", "")
        mensagem = " ".join(limpo.split())
        if mensagem:
            mensagens.append(mensagem)
    if len(mensagens) > 3:
        mensagens[2:] = [" ".join(mensagens[2:])]
    return mensagens


def enfileirar(contato: str, texto: Mensagem, sessao: str) -> None:
    chave = (sessao, contato)
    mensagens = []
    if chave in _pendentes:
        mensagens, temporizador = _pendentes[chave]
        temporizador.cancel()

    mensagens.append(texto)
    temporizador = asyncio.get_running_loop().call_later(
        BUFFER_SEGUNDOS, _fechar_lote, sessao, contato
    )
    _pendentes[chave] = mensagens, temporizador


def _fechar_lote(sessao: str, contato: str) -> None:
    mensagens, _ = _pendentes.pop((sessao, contato))
    tarefa = asyncio.create_task(_responder(contato, mensagens, sessao))
    _tarefas.add(tarefa)
    tarefa.add_done_callback(_tarefas.discard)


@asynccontextmanager
async def _digitando(contato: str, sessao: str):
    await comecar_digitando(contato, sessao=sessao)
    try:
        yield monotonic()
    finally:
        await parar_digitando(contato, sessao=sessao)


async def _esperar_digitacao(mensagem: str, inicio: float) -> None:
    duracao = min(8, 1 + 0.04 * len(mensagem))
    restante = duracao - (monotonic() - inicio)
    if restante > 0:
        await asyncio.sleep(restante)


async def _responder(contato: str, lote: list[Mensagem], sessao: str) -> None:
    # A contagem do próximo lote pode correr enquanto a resposta anterior é enviada.
    async with _travas.setdefault(contato, asyncio.Lock()):
        try:
            # Mantém a ordem de chegada mesmo quando um áudio demora a transcrever.
            partes = [item if isinstance(item, str) else await item for item in lote]
            texto = "\n".join(filter(None, partes))
            if not texto:
                return
            await marcar_como_lida(contato, sessao=sessao)
            historico = pegar_historico(contato)
            async with _digitando(contato, sessao) as inicio:
                resultado = await agent.run(texto, message_history=historico)
                mensagens = dividir_mensagens(resultado.output)
                if not mensagens:
                    return
                await _esperar_digitacao(mensagens[0], inicio)

            await enviar_mensagem(contato, mensagens[0], sessao=sessao)
            for mensagem in mensagens[1:]:
                async with _digitando(contato, sessao) as inicio:
                    await _esperar_digitacao(mensagem, inicio)
                await enviar_mensagem(contato, mensagem, sessao=sessao)

            salvar_historico(contato, resultado.all_messages())
        except Exception:
            logger.exception("Falha ao processar mensagens do WhatsApp")
