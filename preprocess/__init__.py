"""preprocess 패키지 — agent 밖 전처리 (이력서 파싱 등).

`parse_resume_text`가 파싱 본체이고, `parse_resume`(docx 파일)은 그 앞단이다.
새 입력 형식(.txt 등)을 지원할 때도 텍스트로 만들어 `parse_resume_text`에 넘긴다.
"""
from preprocess.resume_parser import docx_to_text, parse_resume, parse_resume_text

__all__ = ["docx_to_text", "parse_resume", "parse_resume_text"]
