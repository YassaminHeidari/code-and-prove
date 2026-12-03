import logging

from dotenv import load_dotenv

from agents.llm_client import LlmClient, TruncatedResponseError


def main() -> None:
    load_dotenv()
    logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")

    client = LlmClient()
    result = client.ask("In one sentence, what is a verification-first coding pipeline?", max_tokens=200)
    print("Answer:", result.text)

    try:
        client.ask("Explain it in detail.", max_tokens=5)
    except TruncatedResponseError as error:
        print("Caught:", error)


if __name__ == "__main__":
    main()