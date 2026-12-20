import asyncio
import logging
import re
from collections import Counter
from contextlib import asynccontextmanager
from time import monotonic
from weakref import WeakValueDictionary

from markdown_it import MarkdownIt
from markdown_it.token import Token
from pydantic_ai.messages import TextPart

from app.agent import Atendimento, agent
from app.config import BUFFER_SEGUNDOS
from app.memory import (
    esta_pausado,
    pegar_historico,
    registrar_cliente,
    registrar_equipe,
    salvar_historico,
)
from app.whatsapp import (
    comecar_digitando,
    enviar_mensagem,
    marcar_como_lida,
    parar_digitando,
)

logger = logging.getLogger(__name__)
log_tempos = logging.getLogger("uvicorn.error")
Mensagem = str | asyncio.Task[str]
_pendentes: dict[tuple[str, str], tuple[list[Mensagem], asyncio.TimerHandle]] = {}
_travas: WeakValueDictionary[str, asyncio.Lock] = WeakValueDictionary()
_equipe_aguardando: Counter[str] = Counter()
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
    chegada = monotonic()
    chave = (sessao, contato)
    mensagens = []
    if chave in _pendentes:
        mensagens, temporizador = _pendentes[chave]
        temporizador.cancel()

    mensagens.append(texto)
    pausado = esta_pausado(contato)
    temporizador = asyncio.get_running_loop().call_later(
        0 if pausado else BUFFER_SEGUNDOS, _fechar_lote, sessao, contato, pausado, chegada
    )
    _pendentes[chave] = mensagens, temporizador


async def receber_equipe(contato: str, texto: str, sessao: str) -> None:
    # Mensagens anteriores ao joinha ficam no histórico, sem gerar resposta.
    pendente = _pendentes.pop((sessao, contato), None)
    if pendente:
        pendente[1].cancel()
    _equipe_aguardando[contato] += 1
    try:
        async with _travas.setdefault(contato, asyncio.Lock()):
            if pendente:
                registrar_cliente(contato, await _resolver(pendente[0]))
            registrar_equipe(contato, texto)
    finally:
        _equipe_aguardando[contato] -= 1
        if not _equipe_aguardando[contato]:
            del _equipe_aguardando[contato]


async def _resolver(lote: list[Mensagem]) -> list[str]:
    return [item if isinstance(item, str) else await item for item in lote]


def _fechar_lote(sessao: str, contato: str, pausado: bool, chegada: float) -> None:
    espera = monotonic() - chegada
    mensagens, _ = _pendentes.pop((sessao, contato))
    tarefa = asyncio.create_task(_responder(contato, mensagens, sessao, pausado, chegada, espera))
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


async def _responder(
    contato: str, lote: list[Mensagem], sessao: str, pausado: bool, chegada: float, espera: float
) -> None:
    digitacoes: list[float] = []
    # A contagem do próximo lote pode correr enquanto a resposta anterior é enviada.
    async with _travas.setdefault(contato, asyncio.Lock()):
        try:
            # Mantém a ordem de chegada mesmo quando um áudio demora a transcrever.
            partes = await _resolver(lote)
            if pausado or contato in _equipe_aguardando or esta_pausado(contato):
                registrar_cliente(contato, partes)
                return
            texto = "\n".join(filter(None, partes))
            if not texto:
                return
            await marcar_como_lida(contato, sessao=sessao)
            if contato in _equipe_aguardando:
                registrar_cliente(contato, partes)
                return
            historico = pegar_historico(contato)
            async with _digitando(contato, sessao) as inicio:
                atendimento = Atendimento(contato, sessao)
                inicio_agente = monotonic()
                resultado = await agent.run(texto, message_history=historico, deps=atendimento)
                tempo_agente = monotonic() - inicio_agente
                historico = resultado.all_messages(output_tool_return_content=atendimento.aviso)
                mensagens = dividir_mensagens(resultado.output)
                if not mensagens:
                    return
                if atendimento.aviso:
                    salvar_historico(contato, historico)
                elif contato not in _equipe_aguardando:
                    await _esperar_digitacao(mensagens[0], inicio)
                digitacao = monotonic() - inicio

            if contato in _equipe_aguardando:
                if not atendimento.aviso:
                    registrar_cliente(contato, partes)
                return
            await enviar_mensagem(contato, mensagens[0], sessao=sessao)
            ultimo_envio = monotonic()
            digitacoes.append(digitacao)
            for indice, mensagem in enumerate(mensagens[1:], start=1):
                async with _digitando(contato, sessao) as inicio:
                    await _esperar_digitacao(mensagem, inicio)
                    digitacao = monotonic() - inicio
                if contato in _equipe_aguardando:
                    historico[-1].parts = [TextPart("\n\n".join(mensagens[:indice]))]
                    break
                await enviar_mensagem(contato, mensagem, sessao=sessao)
                ultimo_envio = monotonic()
                digitacoes.append(digitacao)

            if not atendimento.aviso:
                salvar_historico(contato, historico)
        except Exception:
            logger.exception("Falha ao processar mensagens do WhatsApp")
        finally:
            if digitacoes:
                log_tempos.info(
                    "Resposta WhatsApp | espera=%.3fs agente=%.3fs digitando=[%s] total=%.3fs",
                    espera,
                    tempo_agente,
                    ", ".join(f"{tempo:.3f}s" for tempo in digitacoes),
                    ultimo_envio - chegada,
                )
