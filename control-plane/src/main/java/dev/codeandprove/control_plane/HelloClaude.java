package dev.codeandprove.control_plane;   // use your real package

import com.anthropic.client.AnthropicClient;
import com.anthropic.client.okhttp.AnthropicOkHttpClient;
import com.anthropic.models.messages.Message;
import com.anthropic.models.messages.MessageCreateParams;

public class HelloClaude {

    public static void main(String[] args) {
        AnthropicClient client = AnthropicOkHttpClient.fromEnv();   // reads ANTHROPIC_API_KEY

        MessageCreateParams params = MessageCreateParams.builder()
                .model("claude-haiku-5-5")
                .maxTokens(200)
                .addUserMessage("In one sentence, what is a verification-first coding pipeline?")
                .build();

        Message message = client.messages().create(params);

        message.content().stream()
                .flatMap(block -> block.text().stream())
                .forEach(text -> System.out.println("Answer: " + text.text()));
        System.out.println("Stop reason: " + message.stopReason().orElse(null));
        System.out.println("Input tokens: " + message.usage().inputTokens());
        System.out.println("Output tokens: " + message.usage().outputTokens());
    }
}