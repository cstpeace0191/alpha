# 테스트용 SQLite 경로를 임시 폴더로 돌린다.
# 기본값 /etc/todos 는 CI 러너(일반 사용자)에서 쓰기 권한이 없어 PermissionError 가 난다.
# src.persistence.sqlite 가 import 시점에 경로를 읽으므로, 테스트 모듈보다 먼저 로드되는 여기서 설정한다.
import os
import tempfile

os.environ.setdefault(
    "SQLITE_DB_LOCATION",
    os.path.join(tempfile.mkdtemp(prefix="todo-test-"), "todo.db"),
)
