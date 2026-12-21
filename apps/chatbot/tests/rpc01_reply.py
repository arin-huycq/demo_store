import asyncio
import sys
from pathlib import Path

from demo_store_chatbot.general.fake_provider import FakeProvider
from demo_store_chatbot.general.models import GeneralRequest
from demo_store_chatbot.general.service import GeneralAnswerService
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as pb


async def main(directory: Path) -> None:
    data = (directory / "request.bin").read_bytes()

    request = pb.GenerateReplyRequest.FromString(data)

    assert request.question == "Gỗ sồi có đặc điểm gì?"
    assert request.attempt == 1
    assert request.routing_mode == pb.GENERAL_ONLY

    service = GeneralAnswerService(FakeProvider("Gỗ sồi có vân rõ."))

    reply = await service.answer(GeneralRequest(question=request.question))

    response = pb.GenerateReplyResponse(
        request_id=request.request_id,
        attempt=request.attempt,
        content=reply.content,
        source=pb.GENERAL,
        latency_ms=125,
        usage=[
            pb.ModelUsage(
                operation=pb.GENERATION,
                provider=reply.provider,
                model=reply.model,
                latency_ms=120,
            )
        ],
    )

    (directory / "response.bin").write_bytes(response.SerializeToString())

    response.usage[0].prompt_tokens = 0

    (directory / "response_zero.bin").write_bytes(response.SerializeToString())


if __name__ == "__main__":
    asyncio.run(main(Path(sys.argv[1])))
