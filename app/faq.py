import csv
import logging
import os
from html import escape
from io import StringIO
from pathlib import Path
from threading import Lock
from time import monotonic

import httpx

logger = logging.getLogger(__name__)
COPIA = Path(__file__).resolve().parent.parent / "modelo-faq.csv"
COLUNAS = ("categoria", "pergunta", "resposta")
_trava = Lock()
_faq = ""
_expira_em = 0.0


def _ler_csv(dados: bytes) -> str:
    linhas = csv.DictReader(StringIO(dados.decode("utf-8-sig"), newline=""), strict=True)
    if not set(COLUNAS).issubset(linhas.fieldnames or []):
        raise ValueError("faltam colunas obrigatórias")

    itens = []
    for linha in linhas:
        categoria, pergunta, resposta = ((linha[c] or "").strip() for c in COLUNAS)
        if not any((categoria, pergunta, resposta)):
            continue
        if None in linha or not pergunta or not resposta:
            raise ValueError(f"linha {linhas.line_num} inválida")
        itens.append(f"[{categoria}] {pergunta}\n{resposta}")
    if not itens:
        raise ValueError("FAQ vazia")
    return escape("\n\n".join(itens), quote=False)


def carregar_faq() -> str:
    global _faq, _expira_em

    with _trava:
        if monotonic() < _expira_em:
            return _faq

        url = os.getenv("FAQ_PLANILHA_URL", "").strip()
        if url:
            try:
                resposta = httpx.get(url, follow_redirects=True, timeout=5)
                resposta.raise_for_status()
                _faq = _ler_csv(resposta.content)
            except (httpx.HTTPError, httpx.InvalidURL, ValueError, csv.Error) as erro:
                logger.warning(
                    "Falha ao atualizar a FAQ (%s). Confira o acesso ao CSV e as "
                    "colunas categoria, pergunta e resposta. Usando a última versão disponível.",
                    type(erro).__name__,
                )
            else:
                try:
                    COPIA.parent.mkdir(parents=True, exist_ok=True)
                    COPIA.write_bytes(resposta.content)
                except OSError:
                    logger.warning("Não foi possível salvar a cópia da FAQ.", exc_info=True)

        if not url or not _faq:
            try:
                _faq = _ler_csv(COPIA.read_bytes())
            except (OSError, ValueError, csv.Error) as erro:
                logger.warning("FAQ local indisponível: %s", erro)

        _expira_em = monotonic() + 60
        return _faq
