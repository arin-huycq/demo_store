from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as pb


def test_request_round_trip() -> None:
    request = pb.GenerateReplyRequest(
        request_id="11111111-1111-4111-8111-111111111111",
        attempt=1,
        conversation_id="22222222-2222-4222-8222-222222222222",
        assistant_code="general",
        question="Gỗ sồi có đặc điểm gì?",
        routing_mode=pb.GENERAL_ONLY,
    )

    data = request.SerializeToString()

    restored = pb.GenerateReplyRequest.FromString(data)

    assert restored == request
    assert restored.question == "Gỗ sồi có đặc điểm gì?"
    assert restored.attempt == 1


def test_missing_tokens() -> None:
    usage = pb.ModelUsage(
        provider="test-double",
        model="demo-model",
    )

    data = usage.SerializeToString()

    restored = pb.ModelUsage.FromString(data)

    assert restored.prompt_tokens == 0
    assert not restored.HasField("prompt_tokens")


def test_zero_tokens() -> None:
    usage = pb.ModelUsage(
        provider="test-double",
        model="demo-model",
        prompt_tokens=0,
    )

    data = usage.SerializeToString()

    restored = pb.ModelUsage.FromString(data)

    assert restored.prompt_tokens == 0
    assert restored.HasField("prompt_tokens")
