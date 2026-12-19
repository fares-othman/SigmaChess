-- MySQL 8.4. Apply once to an empty schema using the mysql client.
SET NAMES utf8mb4;
SET time_zone='+00:00';

CREATE TABLE users (
  user_id BIGINT NOT NULL AUTO_INCREMENT,
  username VARCHAR(32) NOT NULL UNIQUE,
  email VARCHAR(254) NOT NULL UNIQUE,
  password_hash VARCHAR(255) NOT NULL,
  google_subject VARCHAR(255) UNIQUE,
  first_name VARCHAR(60) NOT NULL,
  last_name VARCHAR(60) NOT NULL,
  birth_date DATE NOT NULL,
  country VARCHAR(255) NOT NULL,
  photo_url VARCHAR(2048),
  avatar MEDIUMBLOB NULL,
  theme VARCHAR(255) NOT NULL DEFAULT 'default',
  verified_at DATETIME(3),
  login_failures INT NOT NULL DEFAULT 0,
  locked_until DATETIME(3),
  PRIMARY KEY(user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE time_controls (
  time_control_id BIGINT NOT NULL AUTO_INCREMENT,
  category VARCHAR(16) NOT NULL,
  initial_seconds BIGINT NOT NULL,
  increment_seconds DECIMAL(5,2) NOT NULL,
  UNIQUE(initial_seconds,increment_seconds),
  CHECK(initial_seconds>0 AND increment_seconds>=0),
  PRIMARY KEY(time_control_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ai_models (
  model_id BIGINT NOT NULL AUTO_INCREMENT,
  name VARCHAR(255) NOT NULL,
  version VARCHAR(255) NOT NULL,
  UNIQUE(name,version),
  PRIMARY KEY(model_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE games (
  game_id CHAR(36) NOT NULL,
  time_control_id BIGINT NOT NULL,
  mode VARCHAR(255) NOT NULL,
  rated BIGINT NOT NULL,
  initial_fen VARCHAR(255) NOT NULL,
  started_at DATETIME(3) NOT NULL,
  ended_at DATETIME(3),
  result VARCHAR(255) NOT NULL,
  end_reason VARCHAR(255),
  state ENUM('assembling','playing','finished') NOT NULL DEFAULT 'assembling',
  version BIGINT NOT NULL DEFAULT 0,
  turn_started_at DATETIME(3) NOT NULL,
  deadline DATETIME(3) NOT NULL,
  INDEX active_deadlines(state,deadline),
  CHECK(mode IN ('random','friend','ai','local')),
  CHECK(mode <> 'local' OR rated=0),
  CHECK(result IN ('*','1-0','0-1','1/2-1/2')),
  FOREIGN KEY (time_control_id) REFERENCES time_controls(time_control_id),
  PRIMARY KEY(game_id),
  CHECK(rated IN (0,1))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE challenges (
  challenge_id BIGINT NOT NULL AUTO_INCREMENT,
  rated BOOLEAN NOT NULL DEFAULT FALSE,
  expires_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  sender_id BIGINT NOT NULL,
  recipient_id BIGINT NOT NULL,
  time_control_id BIGINT NOT NULL,
  game_id CHAR(36) UNIQUE,
  status VARCHAR(255) NOT NULL,
  FOREIGN KEY (sender_id) REFERENCES users(user_id),
  FOREIGN KEY (recipient_id) REFERENCES users(user_id),
  FOREIGN KEY (time_control_id) REFERENCES time_controls(time_control_id),
  FOREIGN KEY (game_id) REFERENCES games(game_id),
  PRIMARY KEY(challenge_id),
  CHECK(sender_id <> recipient_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE game_seats (
  game_id CHAR(36) NOT NULL,
  color VARCHAR(5) NOT NULL,
  seat_type VARCHAR(10) NOT NULL,
  user_id BIGINT,
  model_id BIGINT,
  local_name VARCHAR(255),
  clock_ms BIGINT NOT NULL,
  rating_before BIGINT,
  rating_after BIGINT,
  UNIQUE(game_id,user_id),
  CHECK(clock_ms >= 0),
  INDEX seat_history(user_id,game_id),
  FOREIGN KEY (game_id) REFERENCES games(game_id),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (model_id) REFERENCES ai_models(model_id),
  PRIMARY KEY(game_id, color),
  CHECK(color IN ('white','black')),
  CHECK((seat_type='account' AND user_id IS NOT NULL AND model_id IS NULL AND local_name IS NULL) OR (seat_type='ai' AND model_id IS NOT NULL AND user_id IS NULL AND local_name IS NULL) OR (seat_type='guest' AND length(trim(coalesce(local_name,'')))>0 AND user_id IS NULL AND model_id IS NULL))
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE game_messages (
  message_id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  game_id CHAR(36) NOT NULL,
  sender_id BIGINT NOT NULL,
  body VARCHAR(1000) NOT NULL,
  sent_at DATETIME(3) NOT NULL,
  INDEX game_chat_page(game_id,message_id),
  FOREIGN KEY (game_id,sender_id) REFERENCES game_seats(game_id,user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE moves (
  game_id CHAR(36) NOT NULL,
  ply BIGINT NOT NULL,
  uci VARCHAR(5) NOT NULL,
  san VARCHAR(20) NOT NULL,
  fen_after VARCHAR(255) NOT NULL,
  clock_after_ms BIGINT NOT NULL,
  FOREIGN KEY (game_id) REFERENCES games(game_id),
  PRIMARY KEY(game_id, ply),
  CHECK(ply >= 1)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE game_events (
  event_id BIGINT NOT NULL AUTO_INCREMENT,
  game_id CHAR(36) NOT NULL,
  actor_color VARCHAR(255) NOT NULL,
  event_type VARCHAR(255) NOT NULL,
  created_at DATETIME(3) NOT NULL,
  version BIGINT NOT NULL,
  payload JSON NOT NULL,
  published_at DATETIME(3),
  UNIQUE(game_id,version),
  INDEX unpublished(published_at,event_id),
  FOREIGN KEY (game_id) REFERENCES games(game_id),
  PRIMARY KEY(event_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE ratings (
  user_id BIGINT NOT NULL,
  category VARCHAR(16) NOT NULL,
  rating BIGINT NOT NULL DEFAULT 1000,
  CHECK(category IN ('Rapid','Blitz','Bullet','Rapid_AI','Blitz_AI','Bullet_AI')),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  PRIMARY KEY(user_id, category)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE move_reviews (
  game_id CHAR(36) NOT NULL,
  ply BIGINT NOT NULL,
  best_uci VARCHAR(255) NOT NULL,
  best_type VARCHAR(255) NOT NULL,
  played_type VARCHAR(255) NOT NULL,
  best_score DOUBLE NOT NULL,
  played_score DOUBLE NOT NULL,
  explanation TEXT NOT NULL,
  PRIMARY KEY(game_id, ply),
  FOREIGN KEY(game_id, ply) REFERENCES moves(game_id, ply)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE analysis_runs (
  run_id BIGINT NOT NULL AUTO_INCREMENT,
  game_id CHAR(36) NOT NULL,
  position_ply BIGINT NOT NULL,
  model_id BIGINT NOT NULL,
  depth BIGINT,
  nodes BIGINT,
  time_ms BIGINT,
  score_cp BIGINT,
  mate_in BIGINT,
  confidence DOUBLE,
  best_uci VARCHAR(255),
  FOREIGN KEY (game_id) REFERENCES games(game_id),
  FOREIGN KEY (model_id) REFERENCES ai_models(model_id),
  PRIMARY KEY(run_id),
  CHECK(position_ply >= 0)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE email_codes (
  code_id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  code_hash VARCHAR(255) NOT NULL,
  purpose VARCHAR(255) NOT NULL,
  expires_at DATETIME(3) NOT NULL,
  used_at DATETIME(3),
  attempts INT NOT NULL DEFAULT 0,
  created_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  INDEX code_lookup(user_id,purpose,code_id),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  PRIMARY KEY(code_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE sessions (
  session_id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  expires_at DATETIME(3) NOT NULL,
  revoked_at DATETIME(3),
  developer_unlocked_at DATETIME(3),
  token_hash BINARY(32) NOT NULL UNIQUE,
  INDEX user_expiry(user_id,expires_at),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  PRIMARY KEY(session_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE friendships (
  friendship_id BIGINT NOT NULL AUTO_INCREMENT,
  requester_id BIGINT NOT NULL,
  addressee_id BIGINT NOT NULL,
  status VARCHAR(255) NOT NULL,
  updated_at DATETIME(3) NOT NULL,
  UNIQUE KEY one_friend_pair ((LEAST(requester_id,addressee_id)),(GREATEST(requester_id,addressee_id))),
  FOREIGN KEY (requester_id) REFERENCES users(user_id),
  FOREIGN KEY (addressee_id) REFERENCES users(user_id),
  PRIMARY KEY(friendship_id),
  CHECK(requester_id <> addressee_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE blocks (
  blocker_id BIGINT NOT NULL,
  blocked_id BIGINT NOT NULL,
  FOREIGN KEY (blocker_id) REFERENCES users(user_id),
  FOREIGN KEY (blocked_id) REFERENCES users(user_id),
  PRIMARY KEY(blocker_id, blocked_id),
  CHECK(blocker_id <> blocked_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE reports (
  report_id BIGINT NOT NULL AUTO_INCREMENT,
  reporter_id BIGINT NOT NULL,
  target_id BIGINT NOT NULL,
  reason TEXT NOT NULL,
  status VARCHAR(255) NOT NULL,
  FOREIGN KEY (reporter_id) REFERENCES users(user_id),
  FOREIGN KEY (target_id) REFERENCES users(user_id),
  PRIMARY KEY(report_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE messages (
  message_id BIGINT NOT NULL AUTO_INCREMENT,
  sender_id BIGINT NOT NULL,
  recipient_id BIGINT NOT NULL,
  body TEXT NOT NULL,
  sent_at DATETIME(3) NOT NULL,
  read_at DATETIME(3),
  INDEX inbox_time(recipient_id,sent_at),
  FOREIGN KEY (sender_id) REFERENCES users(user_id),
  FOREIGN KEY (recipient_id) REFERENCES users(user_id),
  PRIMARY KEY(message_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE notifications (
  notification_id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  title VARCHAR(255) NOT NULL,
  body TEXT NOT NULL,
  created_at DATETIME(3) NULL,
  read_at DATETIME(3),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  PRIMARY KEY(notification_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE puzzles (
  puzzle_id BIGINT NOT NULL AUTO_INCREMENT,
  start_fen VARCHAR(255) NOT NULL,
  solution_line TEXT NOT NULL,
  PRIMARY KEY(puzzle_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE puzzle_attempts (
  attempt_id BIGINT NOT NULL AUTO_INCREMENT,
  user_id BIGINT NOT NULL,
  puzzle_id BIGINT NOT NULL,
  played_line VARCHAR(255) NOT NULL,
  outcome VARCHAR(255) NOT NULL,
  started_at DATETIME(3) NOT NULL,
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (puzzle_id) REFERENCES puzzles(puzzle_id),
  PRIMARY KEY(attempt_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE match_queue (
  id CHAR(36) PRIMARY KEY,
  user_id BIGINT NOT NULL UNIQUE,
  mode ENUM('friend','random') NOT NULL,
  code CHAR(12) UNIQUE,
  time_control_id BIGINT NOT NULL,
  rated BOOLEAN NOT NULL,
  queued_at DATETIME(3) NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
  FOREIGN KEY (user_id) REFERENCES users(user_id),
  FOREIGN KEY (time_control_id) REFERENCES time_controls(time_control_id),
  INDEX pairing(mode,time_control_id,rated,queued_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE command_receipts (
  game_id CHAR(36) NOT NULL,
  user_id BIGINT NOT NULL,
  command_id VARBINARY(96) NOT NULL,
  request_hash BINARY(32) NOT NULL,
  response JSON NOT NULL,
  PRIMARY KEY(game_id,user_id,command_id),
  FOREIGN KEY(game_id,user_id) REFERENCES game_seats(game_id,user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

CREATE TABLE review_jobs (
  game_id CHAR(36) NOT NULL,
  model_id BIGINT NOT NULL,
  next_ply INT UNSIGNED NOT NULL DEFAULT 1,
  status ENUM('queued','running','done','failed') NOT NULL DEFAULT 'queued',
  PRIMARY KEY(game_id,model_id),
  FOREIGN KEY(game_id) REFERENCES games(game_id),
  FOREIGN KEY(model_id) REFERENCES ai_models(model_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

DELIMITER //
CREATE TRIGGER new_match BEFORE INSERT ON games FOR EACH ROW
BEGIN
  IF NEW.state <> 'assembling' THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Assemble seats first'; END IF;
END//
CREATE TRIGGER check_pair BEFORE UPDATE ON games FOR EACH ROW
BEGIN
  IF (OLD.state='finished' AND NEW.state<>'finished') OR
     (OLD.state='playing' AND NEW.state='assembling') OR
     (NEW.state<>'assembling' AND (SELECT COUNT(*) FROM game_seats WHERE game_id=NEW.game_id)<>2)
  THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Invalid match state or seats'; END IF;
END//
CREATE TRIGGER keep_seats BEFORE DELETE ON game_seats FOR EACH ROW
BEGIN
  IF (SELECT state FROM games WHERE game_id=OLD.game_id FOR UPDATE)<>'assembling'
  THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Cannot remove a playing seat'; END IF;
END//
CREATE TRIGGER seat_identity BEFORE UPDATE ON game_seats FOR EACH ROW
BEGIN
  IF OLD.game_id<>NEW.game_id OR OLD.color<>NEW.color OR OLD.seat_type<>NEW.seat_type
     OR NOT (OLD.user_id<=>NEW.user_id) OR NOT (OLD.model_id<=>NEW.model_id)
  THEN SIGNAL SQLSTATE '45000' SET MESSAGE_TEXT='Seat identity is immutable'; END IF;
END//
DELIMITER ;

CREATE VIEW player_profiles AS SELECT user_id,username,first_name,last_name,birth_date,
 TIMESTAMPDIFF(YEAR,birth_date,UTC_DATE()) AS age FROM users;
CREATE VIEW account_seats AS SELECT game_id,color,clock_ms,user_id,rating_before,rating_after FROM game_seats WHERE seat_type='account';
CREATE VIEW ai_seats AS SELECT game_id,color,clock_ms,model_id FROM game_seats WHERE seat_type='ai';
CREATE VIEW guest_seats AS SELECT game_id,color,clock_ms,local_name FROM game_seats WHERE seat_type='guest';
CREATE VIEW played_models AS SELECT m.* FROM ai_models m WHERE EXISTS(SELECT 1 FROM ai_seats s WHERE s.model_id=m.model_id);
CREATE VIEW analyzing_models AS SELECT m.* FROM ai_models m WHERE EXISTS(SELECT 1 FROM analysis_runs r WHERE r.model_id=m.model_id);
CREATE VIEW active_models AS SELECT * FROM played_models UNION SELECT * FROM analyzing_models;
CREATE VIEW dual_role_models AS SELECT * FROM played_models INTERSECT SELECT * FROM analyzing_models;
CREATE VIEW seated_competitors AS SELECT 'account' AS source,user_id AS source_id FROM account_seats UNION SELECT 'ai',model_id FROM ai_seats;
CREATE VIEW challenge_terms AS SELECT DISTINCT sender_id,recipient_id,time_control_id FROM challenges;

INSERT INTO time_controls(time_control_id,category,initial_seconds,increment_seconds) VALUES
(1,'Rapid',900,10),(2,'Rapid',900,0),(3,'Rapid',600,5),(4,'Rapid',600,0),
(5,'Blitz',300,3),(6,'Blitz',300,0),(7,'Blitz',180,3),(8,'Blitz',180,0),
(9,'Bullet',120,0),(10,'Bullet',120,1.5);
INSERT INTO ai_models(model_id,name,version) VALUES (1,'Sigma','engine_v1');
-- Additive upgrade for checkouts that installed the 23-table foundation.
CREATE TABLE IF NOT EXISTS google_handoffs (
  challenge BINARY(32) PRIMARY KEY,
  proof_hash BINARY(32) NOT NULL,
  google_subject VARCHAR(255) CHARACTER SET ascii COLLATE ascii_bin NOT NULL,
  email VARCHAR(254) NOT NULL,
  expires_at DATETIME(3) NOT NULL,
  INDEX handoff_expiry(expires_at)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
