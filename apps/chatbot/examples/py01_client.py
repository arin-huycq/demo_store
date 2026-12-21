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
        routing_mode=messages.GENERAL_ONLY,
    )
    metadata = () if args.no_identity else (("x-demo-service", "store-api"),)
    print(
        f"Sending request_id={outgoing_message.request_id} "
        f"attempt={outgoing_message.attempt}"
    )
    async with grpc.aio.insecure_channel(f"127.0.0.1:{args.port}") as channel:
        stub = chatbot_api.ChatbotServiceStub(channel)
        response = await stub.GenerateReply(
            outgoing_message, metadata=metadata, timeout=args.timeout
        )

    print(response)
    print("prompt_tokens present:", response.usage[0].HasField("prompt_tokens"))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="PY-01 local gRPC client")
    parser.add_argument("--port", type=int, default=50051)
    parser.add_argument("--question", default="Gỗ sồi có đặc điểm gì?")
    parser.add_argument("--attempt", type=int, default=1)
    parser.add_argument(
        "--timeout", type=float, default=3.0, help="RPC timeout in seconds"
    )
    parser.add_argument("--no-identity", action="store_true")
    try:
        asyncio.run(main(parser.parse_args()))
    except grpc.aio.AioRpcError as error:
        raise SystemExit(f"{error.code().name} - {error.details()}") from None
