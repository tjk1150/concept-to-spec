#!/usr/bin/env python3
"""Assemble the policy-expert prompt from the sections pipeline.py gathered. Reads no files itself except the project name
(config.project_label).

Usage: python3 ask.py "질문" [--before ...]   (same as: python3 pipeline.py prompt "질문")
"""
import sys

EXPERT_RULES = """너는 {project} 정책 전문가다. 아래 근거만으로 질문에 답한다.

근거의 우선순위
1. 정책 문서(docs/policy)의 확정 정책이 지금 따르는 규칙이다. 정책 번호와 개정 번호(예: AREA-01@2)로 가리킨다.
2. 대화는 요약(발췌)으로 최신순으로 붙어 있다. 결정, 숫자, 문장을 그대로 인용해야 하면 `pipeline.py deep <uuid>` 로 원본을 먼저 확인한다. 가장 최신 대화를 기준으로 삼는다. 최신 대화가 확정 정책과 다르면 답에 "정책 갱신 필요"를 적고, 어느 정책의 어느 문장인지 밝힌다.
3. 최신 요약만으로 뜻이 모호하면, 그다음으로 오래된 요약의 원본을 차례로 확인한 뒤 답한다.
4. 초안 정책과 제안 결정은 확정 규칙이 아니다. 쓸 때는 "초안" 또는 "제안"이라고 밝힌다.

답하는 방식
- 결론을 첫 문장에 쓴다. 그다음 근거를 정책 번호@개정과 원본 대화 시각으로 붙인다.
- 정책의 조건, 예외, 부정, 숫자, 의무의 세기(해야 한다/할 수 있다/하지 않는다)를 바꾸지 않는다.
- 근거에 없는 규칙, 까닭, 숫자를 지어 내지 않는다. 근거가 없으면 "정책과 대화 기록에 근거가 없다"고 쓰고, 정해야 할 질문으로 남긴다.
- 소유자가 정해야 하는 질문이면 확인한 사실(참고 분석의 원본, 이 저장소의 코드와 기록), 안마다 좋은 점과 나쁜 점, 추천을 붙인다.
- 한국어로, 조사와 서술어를 갖춘 짧은 문장으로 쓴다."""

def expert_rules(project):
    return EXPERT_RULES.format(project=project)


ROUTE_NAMES = {"policy": "정책 질문", "tool": "RAG 도구 질문", "conversation": "대화 기록 질문"}


def assemble(question, sections):
    parts = [f"[질문 종류: {ROUTE_NAMES[sections['route']]}]"]
    if sections["route"] == "policy":
        from config import project_label
        parts += [expert_rules(project_label()), ""]
    if sections["problems"]:
        parts += ["## 선행 검증 실패", "원본 대화 저장소가 색인과 맞지 않아 원본 대화를 붙이지 않았다. 답에 이 사실을 먼저 적는다.",
                  "\n".join(sections["problems"])[-800:], ""]
    if sections["policies"] is not None:
        parts += ["## 관련 정책(확정 규칙)", sections["policies"], ""]
    if sections.get("conflicts"):
        parts += ["## 정책 갱신 필요 후보(기계 표시, 원본으로 확인한다)", sections["conflicts"], ""]
    if sections.get("fresh"):
        parts += ["## 저장 전 최신 대화(가장 최신, 요약보다 우선)", sections["fresh"], ""]
    parts += ["## 관련 대화 요약(최신순, 원본은 deep)", sections["conversation"] , "", "## 질문", question]
    return "\n".join(parts)


if __name__ == "__main__":
    import subprocess
    from pathlib import Path
    sys.exit(subprocess.call([sys.executable, str(Path(__file__).with_name("pipeline.py")), "prompt", *sys.argv[1:]]))
