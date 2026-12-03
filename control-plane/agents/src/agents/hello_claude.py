import anthropic
from dotenv import load_dotenv


def main() -> None:
    load_dotenv()                       # reads ANTHROPIC_API_KEY from your .env file
    client = anthropic.Anthropic()      # finds the key in the environment by itself

    message = client.messages.create(
        model="claude-haiku-5-5",       # the cheapest model, good for tests
        max_tokens=5,                 # for example 200
        messages=[
            {"role": "user", "content": "In one sentence, what is a verification-first coding pipeline?"}
        ],
    )

    print("Answer:", message.content[0].text)
    print("Stop reason:", message.stop_reason)
    print("Input tokens:", message.usage.input_tokens)
    print("Output tokens:", message.usage.output_tokens)


if __name__ == "__main__":
    main()