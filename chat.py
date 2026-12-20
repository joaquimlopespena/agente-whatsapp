import os

os.environ["PYDANTIC_AI_NO_BANNER"] = "1"

from app.agent import Atendimento, agent
from app.memory import pegar_historico, registrar_equipe, registrar_se_pausado, salvar_historico
from app.ritmo import dividir_mensagens


def main() -> None:
    contato = "joaquim"
    while True:
        mensagem = input(f"Você ({contato}): ").strip()
        if mensagem.lower() == "sair":
            break
        if not mensagem:
            continue

        partes = mensagem.split(maxsplit=1)
        if partes[0].lower() == "/contato":
            if len(partes) == 1:
                print("Use /contato nome")
            else:
                contato = partes[1]
                print(f"Contato atual: {contato}")
            continue

        if partes[0].lower() == "/equipe":
            if len(partes) == 1:
                print("Use /equipe <texto> ou /equipe 👍")
            else:
                registrar_equipe(contato, partes[1])
            continue

        if registrar_se_pausado(contato, [mensagem]):
            continue
        historico = pegar_historico(contato)
        atendimento = Atendimento(contato)
        resultado = agent.run_sync(mensagem, message_history=historico, deps=atendimento)
        salvar_historico(contato, resultado.all_messages(output_tool_return_content=atendimento.aviso))
        for resposta in dividir_mensagens(resultado.output):
            print("Atendente:", resposta)
        uso = resultado.usage
        print(f"Tokens de entrada: {uso.input_tokens} | Tokens de saída: {uso.output_tokens}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nChat encerrado.")
