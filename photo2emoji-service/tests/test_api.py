# -*- coding: utf-8 -*-
"""Photo2Emoji API 테스트 — 모델을 실제로 로드해 end-to-end 검증.

**스킵 게이트는 가중치를 본다.** 이전에는 FER 테스트 이미지 폴더(작성자 홈
디렉터리를 가리키는 하드코딩된 절대경로)의 존재를 모듈 수준에서 검사했는데,
그 폴더는 **어느 테스트에도 실질적으로 필요하지 않았고**
대신 아래 6개를 실제로 막는 `model_fixed.keras`는 검사하지 않았다. 결과적으로
남의 머신이나 CI에서는 매칭 규칙 테스트까지 함께 스킵되면서 전부 초록으로 보였다.

지금은 경로 상수가 `app.main.MODEL_PATH`(환경변수 `MODEL_PATH`로 바꿀 수 있다)이고,
모델을 필요로 하지 않는 4개는 `test_matching.py`로 분리했다.

**입력 이미지는 생성한다.** 아래 테스트는 응답 구조·확률 합·확신도 범위만 단정하고
예측 클래스의 정답 여부는 단정하지 않으므로(모델 정확도 0.5954), 실제 표정 사진이
필요하지 않다. 생성 이미지를 쓰면 저장소에 없는 데이터셋에 대한 의존이 사라지고,
덤으로 임의 크기·컬러 입력이 `_preprocess`를 통과하는지까지 확인하게 된다.
"""
import importlib.util
import io
import math
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient
from PIL import Image

from app.main import MODEL_PATH, app
from app.matching import FER

# 전제조건은 두 가지고 서로 독립이다. 무엇이 없어서 스킵됐는지 메시지에서 바로
# 읽히지 않으면 "왜 스킵되지"를 다시 파봐야 하므로 둘을 구분해 적는다.
# find_spec 은 tensorflow 를 import 하지 않아 수집 비용이 없다.
_MISSING = []
if not Path(MODEL_PATH).exists():
    _MISSING.append(f"가중치 {MODEL_PATH}")
if importlib.util.find_spec("tensorflow") is None:
    _MISSING.append("tensorflow (requirements.txt)")

pytestmark = pytest.mark.skipif(
    bool(_MISSING),
    reason="없음: " + " / ".join(_MISSING) + " — README '모델 출처와 재현' 참고",
)


@pytest.fixture(scope="module")
def client():
    # with 블록이 startup 이벤트(모델 로드)를 실제로 실행한다
    with TestClient(app) as c:
        yield c


def _png(size=(48, 48), mode="L") -> bytes:
    """결정적인 테스트 이미지. 균일한 회색이 아니라 기울기를 넣는다 —
    단색 입력은 전처리 버그(예: 정규화 누락)를 가려버린다."""
    w, h = size
    grad = np.tile(np.linspace(0, 255, w, dtype=np.uint8), (h, 1))
    img = Image.fromarray(grad, mode="L").convert(mode)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# --- /health -------------------------------------------------------------

def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    body = r.json()
    assert body["model_loaded"] is True
    assert body["classes"] == FER


# --- /predict 구조 검증 ---------------------------------------------------

def test_predict_structure(client):
    r = client.post("/predict", files={"file": ("gradient.png", _png(), "image/png")})
    assert r.status_code == 200
    body = r.json()

    probs = body["probabilities"]
    assert set(probs.keys()) == set(FER)
    total = sum(probs.values())
    assert math.isclose(total, 1.0, abs_tol=0.01), f"확률 합이 1이 아님: {total}"

    assert body["predicted_class"] in FER
    assert 1 / 7 <= body["confidence"] <= 1.0  # argmax는 균등분포(1/7)보다 낮을 수 없다
    assert body["emoji"], "이모지가 비어 있음"
    assert body["emoji_name"]


@pytest.mark.parametrize("size,mode", [((200, 150), "RGB"), ((17, 93), "L")])
def test_predict_accepts_arbitrary_input(client, size, mode):
    """임의 크기·컬러 입력이 48×48 그레이스케일로 변환돼 처리된다.

    정확한 클래스는 단정하지 않는다(모델 정확도 0.5954) — 구조와 범위만 본다.
    """
    r = client.post("/predict", files={"file": ("x.png", _png(size, mode), "image/png")})
    assert r.status_code == 200
    body = r.json()
    assert body["predicted_class"] in FER
    assert 1 / 7 <= body["confidence"] <= 1.0
    assert body["emoji"]


# --- 잘못된 입력 ----------------------------------------------------------

def test_predict_non_image(client):
    r = client.post("/predict", files={"file": ("x.txt", b"this is not an image", "text/plain")})
    assert 400 <= r.status_code < 500, f"4xx여야 하는데 {r.status_code}"


def test_predict_empty_file(client):
    r = client.post("/predict", files={"file": ("empty.png", b"", "image/png")})
    assert 400 <= r.status_code < 500
