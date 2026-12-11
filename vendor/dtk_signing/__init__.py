"""Douyin request signers vendored from Evil0ctal/Douyin_TikTok_Download_API
(src/dtk/signing/native, v5.1.10). Apache-2.0 - see LICENSE and NOTICE here.
Kept: sm3, abogus, websign (Douyin) and tiktok_sign (+ browser_query from
signing/base.py). Their dtk.* imports were made relative.
"""
from .abogus import ABogus
from . import websign

__all__ = ["ABogus", "websign"]
