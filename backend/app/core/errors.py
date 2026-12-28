from fastapi import HTTPException

MESSAGES = {
    "UNAUTHORIZED": (401, "로그인이 필요합니다."),
    "FORBIDDEN": (403, "관리자만 사용할 수 있습니다."),
    "USER_NOT_FOUND": (404, "사용자를 찾을 수 없습니다."),
    "CANNOT_DEACTIVATE_SELF": (409, "자신의 계정은 비활성화할 수 없습니다."),
    "EMAIL_TAKEN": (409, "이미 가입된 이메일입니다."),
    "INVALID_CREDENTIALS": (401, "이메일 또는 비밀번호가 올바르지 않습니다."),
    "ASSET_NOT_FOUND": (404, "종목을 찾을 수 없습니다."),
    "ORDER_NOT_FOUND": (404, "주문을 찾을 수 없습니다."),
    "NOTIFICATION_NOT_FOUND": (404, "알림을 찾을 수 없습니다."),
    "ORDER_NOT_PENDING": (409, "대기 중인 주문이 아닙니다."),
    "INSUFFICIENT_CASH": (422, "잔액이 부족합니다."),
    "INSUFFICIENT_QUANTITY": (422, "매도 가능 수량이 부족합니다."),
    "TRADING_HALTED": (422, "거래가 정지된 종목입니다."),
    "INVALID_TICK_SIZE": (422, "호가 단위에 맞지 않는 가격입니다."),
    "PRICE_OUT_OF_RANGE": (422, "가격 제한폭을 벗어났습니다."),
    "WATCHLIST_FULL": (422, "관심 종목은 50개까지 등록할 수 있습니다."),
    "AMOUNT_TOO_SMALL": (422, "환전 금액이 너무 작습니다."),
    "FX_RATE_ERROR": (502, "환율을 조회할 수 없습니다."),
    "MARKET_DATA_ERROR": (502, "시세를 조회할 수 없습니다."),
    "RATE_LIMITED": (429, "요청이 너무 많습니다. 잠시 후 다시 시도해 주세요."),
    "INTERNAL_ERROR": (500, "요청을 처리하지 못했습니다."),
}


def api_error(code: str, headers: dict[str, str] | None = None) -> HTTPException:
    status, message = MESSAGES[code]
    detail = {"code": code, "message": message}
    return HTTPException(status_code=status, detail=detail, headers=headers)
