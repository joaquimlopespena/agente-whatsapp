from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv
from pydantic_ai import Agent

load_dotenv()

PROMPT_PATH = Path(__file__).resolve().parent.parent / "prompts" / "system_prompt.md"
FUSO = ZoneInfo("America/Sao_Paulo")
DIAS_SEMANA = (
    "segunda-feira", "terça-feira", "quarta-feira", "quinta-feira",
    "sexta-feira", "sábado", "domingo",
)

agent = Agent(
    "openai:gpt-6-luna",
    instructions=PROMPT_PATH.read_text(encoding="utf-8"),
)


@agent.instructions
def data_e_hora_atual() -> str:
    agora = datetime.now(FUSO)
    dia = DIAS_SEMANA[agora.weekday()]
    return (
        f"Hoje é {dia}, {agora:%d/%m/%Y}. Agora são {agora:%Hh%M} em São Paulo. "
        "Usa essa referência para interpretar datas relativas e conferir se a "
        "barbearia está aberta pelo horário de funcionamento."
    )
