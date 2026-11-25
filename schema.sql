-- 선원 휴식시간 준수 계산기 DB 구조
-- 일시는 모두 'YYYY-MM-DD HH:MM' 형식의 문자열로 저장한다.

-- 선원 테이블
CREATE TABLE IF NOT EXISTS crew (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,  -- 선원 번호
    vessel_name TEXT NOT NULL,                      -- 선박 이름
    name        TEXT NOT NULL,                      -- 선원 이름 (가상)
    rank        TEXT NOT NULL,                      -- 직책 (예: 1항사, 갑판수)
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M', 'now', 'localtime'))
);

-- 근무/휴식 기록 테이블
CREATE TABLE IF NOT EXISTS records (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,  -- 기록 번호
    crew_id     INTEGER NOT NULL,                   -- 어느 선원의 기록인지
    record_type TEXT NOT NULL CHECK (record_type IN ('WORK', 'REST')),  -- 근무 또는 휴식
    start_dt    TEXT NOT NULL,                      -- 시작일시
    end_dt      TEXT NOT NULL,                      -- 종료일시
    created_at  TEXT NOT NULL DEFAULT (strftime('%Y-%m-%d %H:%M', 'now', 'localtime')),
    -- 선원이 삭제되면 그 선원의 기록도 함께 삭제된다
    FOREIGN KEY (crew_id) REFERENCES crew (id) ON DELETE CASCADE
);
