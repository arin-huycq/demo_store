"""Đo client FULL trên bộ sơn tổng hợp. Dùng sau khi nạp fixture, trước khi đổi cache."""

import argparse
import json
from uuid import uuid4

import grpc
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2 as pb
from demo_store_chatbot.generated.chatbot.v1 import chatbot_pb2_grpc as rpc

# Mọi câu hỏi và ID ở đây đều là dữ liệu tổng hợp.
CASES = [
    ("shipping", "Chính sách giao hàng của shop?", "FAQ", []),
    ("shipping-ascii", "CHINH SACH GIAO HANG?", "FAQ", []),
    ("water-paint", "Sơn nước là gì?", "CACHE", []),
    ("order-missing", "Đơn hàng ORDER-001 đã thanh toán chưa?", "BUSINESS", []),
    ("stock", "Sơn mã X còn hàng không?", "BUSINESS", []),
    ("warranty", "Chính sách bảo hành sơn?", "RAG", ["EMBEDDING", "GENERATION"]),
    ("roller", "Cách lăn sơn?", "RAG", ["EMBEDDING", "GENERATION"]),
    ("palette", "Bảng màu sơn demo", "RAG", ["EMBEDDING", "GENERATION"]),
    ("deleted", "Đổi trả", "GENERAL", ["EMBEDDING", "GENERATION"]),
    ("unrelated", "Vì sao trời xanh?", "GENERAL", ["EMBEDDING", "GENERATION"]),
]


def evaluate(port: int):
    failures = 0
    with grpc.insecure_channel(
        f"127.0.0.1:{port}", options=[("grpc.enable_retries", 0)]
    ) as channel:
        grpc.channel_ready_future(channel).result(timeout=12)
        client = rpc.ChatbotServiceStub(channel)
        for case, question, expected, operations in CASES:
            req = pb.GenerateReplyRequest(
                routing_mode=pb.FULL,
                question=question,
                assistant_code="general",
                request_id=str(uuid4()),
                attempt=1,
                conversation_id=str(uuid4()),
            )
            report = {"case": case, "expected": expected, "expected_usage": operations}
            try:
                reply = client.GenerateReply(
                    req, metadata=(("x-demo-service", "store-api"),), timeout=20
                )
                source = pb.AnswerSource.Name(reply.source)
                actual = [
                    pb.ModelOperation.Name(item.operation) for item in reply.usage
                ]
                success = (
                    reply.request_id == req.request_id
                    and reply.attempt == req.attempt
                    and bool(reply.content.strip())
                    and actual == operations
                    and source == expected
                )
                report.update(
                    actual=source, latency_ms=reply.latency_ms, usage=actual, ok=success
                )
            except grpc.RpcError as exc:
                report.update(ok=False, error=exc.code().name)
            print(json.dumps(report))
            failures += not report["ok"]
    if failures:
        raise SystemExit(f"{failures} FULL cases failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--port", type=int, default=50051)
    evaluate(parser.parse_args().port)
