"""Tên DTO của bài tập PY-01 vẫn dùng trong kiểm thử hợp đồng qua file."""

from ..prompt.builder import Prompt as GeneralRequest
from ..providers.base import Generation as GeneralReply

__all__ = ["GeneralReply", "GeneralRequest"]
