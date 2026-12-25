import argparse
import asyncio
from uuid import uuid4

import grpc
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as messages
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2_grpc as chatbot_api


async def main(args: argparse.Namespace) -> None:
    outgoing_message = messages.GenerateReplyRequest(
        request_id=str(uuid4()),
        attempt=args.attempt,
        conversation_id=str(uuid4()),
        assistant_code="general",
        question=args.question,
        routing_mode=messages.FULL,
    )
    metadata = () if args.no_identity else (("x-demo-service", "store-api"),)
    print(
        f"Sending request_id={outgoing_message.request_id} attempt={outgoing_message.attempt}"
    )
    async with grpc.aio.insecure_channel(
        f"127.0.0.1:{args.port}", options=[("grpc.enable_retries", 0)]
    ) as channel:
        stub = chatbot_api.ChatbotServiceStub(channel)
        response = await stub.GenerateReply(
            outgoing_message, metadata=metadata, timeout=args.timeout
        )

    print(
        "source", messages.AnswerSource.Name(response.source), "ms", response.latency_ms
    )
    print(
        "operations",
        [messages.ModelOperation.Name(item.operation) for item in response.usage],
    )
    print(response.content)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="FULL local gRPC client")
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--question", default="Chính sách giao hàng của shop?")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument(
        "--timeout", type=float, default=20.0, help="RPC timeout in seconds"
    )
    parser.add_argument("--no-identity", action="store_true")
    try:
        asyncio.run(main(parser.parse_args()))
    except grpc.aio.AioRpcError as error:
        raise SystemExit(f"{error.code().name} - {error.details()}") from None
