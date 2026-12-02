# -*- coding: utf-8 -*-
"""이모지 매칭 규칙 단위 테스트 — 모델도 데이터셋도 필요 없다.

`test_api.py`에서 떼어냈다. 이 4개는 `emoji_df.csv`(저장소에 포함)와 numpy만
쓰는데, 한 파일에 있던 동안 모듈 수준 skipif에 같이 걸려 **FER 이미지가 없으면
함께 스킵됐다**. 실제로는 어느 환경에서도 돌 수 있는 테스트라, CI가 가중치 없이
검증할 수 있는 유일한 부분이기도 하다.

검증 대상은 `이모지_매칭_파이프라인.ipynb` §3~§6의 규칙이다. 서비스가 노트북과
다른 이모지를 내놓으면 안 되므로, 매핑표 크기와 클래스별 개수까지 고정한다.
"""
import math
from pathlib import Path

import numpy as np
import pytest

from app.matching import FER, assign_emoji, build_mapping

EMOJI_CSV = Path(__file__).resolve().parent.parent / "emoji_df.csv"


@pytest.fixture(scope="module")
def mapping():
    return build_mapping(str(EMOJI_CSV))


def _vec(**kw):
    v = np.zeros(7)
    for cls, p in kw.items():
        v[FER.index(cls)] = p
    return v


def test_matching_happy_strong(mapping):
    """확신도 0.92 → happy의 강한(0.9) 이모지 계열."""
    emoji, cls, conf, name = assign_emoji(_vec(happy=0.92, neutral=0.05, surprised=0.03), mapping)
    assert cls == "happy" and math.isclose(conf, 0.92)
    row = mapping[mapping.emoji == emoji].iloc[0]
    assert row.intensity == 0.90, f"강한 이모지가 아님: {emoji} ({row.intensity})"


def test_matching_sad(mapping):
    emoji, cls, conf, name = assign_emoji(_vec(sad=0.88, fearful=0.07, neutral=0.05), mapping)
    assert cls == "sad"
    assert mapping[mapping.emoji == emoji].iloc[0].fer == "sad"


def test_matching_low_confidence_weak(mapping):
    """확신도 0.35 → happy의 약한(0.3) 이모지 계열."""
    emoji, cls, conf, name = assign_emoji(_vec(happy=0.35, neutral=0.33, sad=0.32), mapping)
    assert cls == "happy"
    row = mapping[mapping.emoji == emoji].iloc[0]
    assert row.intensity == 0.30, f"약한 이모지가 아님: {emoji} ({row.intensity})"


def test_matching_table_counts(mapping):
    """매핑표는 파이프라인 노트북과 동일하게 54/105."""
    assert len(mapping) == 54
    counts = mapping.fer.value_counts()
    assert counts["happy"] == 21 and counts["sad"] == 16 and counts["disgusted"] == 2
