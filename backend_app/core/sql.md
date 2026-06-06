# MySQL 建表语句

```sql
CREATE DATABASE IF NOT EXISTS spoken_english
  DEFAULT CHARACTER SET utf8mb4
  DEFAULT COLLATE utf8mb4_0900_ai_ci;

USE spoken_english;

CREATE TABLE users (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  username VARCHAR(64) NOT NULL,
  email VARCHAR(128) DEFAULT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_users_username (username),
  UNIQUE KEY uk_users_email (email)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户表';

CREATE TABLE scenarios (
  id INT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  code VARCHAR(32) NOT NULL,
  name VARCHAR(64) NOT NULL,
  description VARCHAR(255) DEFAULT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_scenarios_code (code)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='练习场景表';


CREATE TABLE practice_messages (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  user_id BIGINT UNSIGNED DEFAULT NULL,
  scenario_code VARCHAR(32) NOT NULL,
  session_id VARCHAR(64) NOT NULL,
  content TEXT NOT NULL COMMENT 'Redis 对话历史压缩后的内容',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_messages_session_id (session_id),
  KEY idx_messages_created_at (created_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='对话消息表';

CREATE TABLE corrections (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  session_id VARCHAR(64) NOT NULL,
  user_id BIGINT UNSIGNED DEFAULT NULL,
  error_type VARCHAR(32) NOT NULL,
  original_text TEXT NOT NULL,
  corrected_text TEXT NOT NULL,
  feedback TEXT DEFAULT NULL,
  suggested_expression TEXT DEFAULT NULL,
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  KEY idx_corrections_session_id (session_id),
  KEY idx_corrections_user_type (user_id, error_type)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='纠错明细表';

CREATE TABLE practice_summaries (
  id BIGINT UNSIGNED PRIMARY KEY AUTO_INCREMENT,
  session_id VARCHAR(64) NOT NULL,
  summary JSON NOT NULL COMMENT '课后总结JSON，包含 scores/summary_text/strengths/improvements/practice_plan/correction_overview/dialogue_overview',
  created_at TIMESTAMP NOT NULL DEFAULT CURRENT_TIMESTAMP,
  UNIQUE KEY uk_summaries_session_id (session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='课后总结表';
```

`practice_summaries.summary` 建议包含的关键 key：

```json
{
  "scores": {
    "pronunciation": 0,
    "fluency": 0,
    "grammar": 0,
    "vocabulary": 0,
    "interaction": 0,
    "overall": 0
  },
  "summary_text": "本次练习的整体评价",
  "strengths": ["表现好的地方"],
  "improvements": ["需要改进的地方"],
  "practice_plan": ["后续练习建议"],
  "correction_overview": {
    "total_count": 0,
    "main_error_types": ["grammar", "pronunciation", "vocabulary"]
  },
  "dialogue_overview": {
    "scenario": "interview",
    "turn_count": 0,
    "compressed_content": "Redis 对话历史压缩后的摘要"
  }
}
```
