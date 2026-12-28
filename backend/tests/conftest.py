import os

# app/.env 값과 무관하게 테스트 설정을 고정한다
os.environ["JWT_SECRET"] = "test-secret-test-secret-test-secret"
os.environ["MARKET_DATA_PROVIDER"] = "mock"
os.environ["MARKET_ALWAYS_OPEN"] = "false"
os.environ["SCHEDULER_ENABLED"] = "false"
os.environ["DATABASE_URL"] = ""
