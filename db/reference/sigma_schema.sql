PRAGMA foreign_keys=ON;
CREATE TABLE users (
  user_id INTEGER NOT NULL,
  username TEXT NOT NULL UNIQUE,
  email TEXT NOT NULL UNIQUE,
  password_hash TEXT NOT NULL,
  google_subject TEXT,
  first_name TEXT NOT NULL,
  last_name TEXT NOT NULL,
  birth_date TEXT NOT NULL,
  country TEXT NOT NULL,
  photo_url TEXT,
  theme TEXT NOT NULL,
  verified_at TEXT,
  PRIMARY KEY(user_id)
);
CREATE TABLE time_controls (
  time_control_id INTEGER NOT NULL,
  category TEXT NOT NULL,
  initial_seconds INTEGER NOT NULL,
  increment_seconds INTEGER NOT NULL,
  PRIMARY KEY(time_control_id)
);
CREATE TABLE challenges (
  challenge_id INTEGER NOT NULL,
  sender_id INTEGER NOT NULL REFERENCES users(user_id),
  recipient_id INTEGER NOT NULL REFERENCES users(user_id),
  time_control_id INTEGER NOT NULL REFERENCES time_controls(time_control_id),
  game_id INTEGER UNIQUE REFERENCES games(game_id),
  status TEXT NOT NULL,
  PRIMARY KEY(challenge_id),
  CHECK(sender_id <> recipient_id)
);
CREATE TABLE games (
  game_id INTEGER NOT NULL,
  time_control_id INTEGER NOT NULL REFERENCES time_controls(time_control_id),
  mode TEXT NOT NULL,
  rated INTEGER NOT NULL,
  initial_fen TEXT NOT NULL,
  started_at TEXT NOT NULL,
  ended_at TEXT,
  result TEXT NOT NULL,
  end_reason TEXT,
  PRIMARY KEY(game_id),
  CHECK(rated IN (0,1))
);
CREATE TABLE game_seats (
  game_id INTEGER NOT NULL REFERENCES games(game_id) DEFERRABLE INITIALLY DEFERRED,
  color TEXT NOT NULL,
  seat_type TEXT NOT NULL,
  user_id INTEGER REFERENCES users(user_id),
  model_id INTEGER REFERENCES ai_models(model_id),
  local_name TEXT,
  clock_ms INTEGER NOT NULL,
  rating_before INTEGER,
  rating_after INTEGER,
  PRIMARY KEY(game_id, color),
  CHECK(color IN ('white','black')),
  CHECK((seat_type='account' AND user_id IS NOT NULL AND model_id IS NULL AND local_name IS NULL) OR (seat_type='ai' AND model_id IS NOT NULL AND user_id IS NULL AND local_name IS NULL) OR (seat_type='guest' AND length(trim(coalesce(local_name,'')))>0 AND user_id IS NULL AND model_id IS NULL))
);
CREATE TABLE ai_models (
  model_id INTEGER NOT NULL,
  name TEXT NOT NULL,
  version TEXT NOT NULL,
  PRIMARY KEY(model_id)
);
CREATE TABLE moves (
  game_id INTEGER NOT NULL REFERENCES games(game_id),
  ply INTEGER NOT NULL,
  uci TEXT NOT NULL,
  san TEXT NOT NULL,
  fen_after TEXT NOT NULL,
  clock_after_ms INTEGER NOT NULL,
  PRIMARY KEY(game_id, ply),
  CHECK(ply >= 1)
);
CREATE TABLE game_events (
  event_id INTEGER NOT NULL,
  game_id INTEGER NOT NULL REFERENCES games(game_id),
  actor_color TEXT NOT NULL,
  event_type TEXT NOT NULL,
  created_at TEXT NOT NULL,
  PRIMARY KEY(event_id)
);
CREATE TABLE ratings (
  user_id INTEGER NOT NULL REFERENCES users(user_id),
  category TEXT NOT NULL,
  rating INTEGER NOT NULL,
  PRIMARY KEY(user_id, category)
);
CREATE TABLE move_reviews (
  game_id INTEGER NOT NULL,
  ply INTEGER NOT NULL,
  best_uci TEXT NOT NULL,
  best_type TEXT NOT NULL,
  played_type TEXT NOT NULL,
  best_score REAL NOT NULL,
  played_score REAL NOT NULL,
  explanation TEXT NOT NULL,
  PRIMARY KEY(game_id, ply),
  FOREIGN KEY(game_id, ply) REFERENCES moves(game_id, ply)
);
CREATE TABLE analysis_runs (
  run_id INTEGER NOT NULL,
  game_id INTEGER NOT NULL REFERENCES games(game_id),
  position_ply INTEGER NOT NULL,
  model_id INTEGER NOT NULL REFERENCES ai_models(model_id),
  depth INTEGER,
  nodes INTEGER,
  time_ms INTEGER,
  score_cp INTEGER,
  mate_in INTEGER,
  confidence REAL,
  best_uci TEXT,
  PRIMARY KEY(run_id),
  CHECK(position_ply >= 0)
);
CREATE TABLE email_codes (
  code_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(user_id),
  code_hash TEXT NOT NULL,
  purpose TEXT NOT NULL,
  expires_at TEXT NOT NULL,
  used_at TEXT,
  PRIMARY KEY(code_id)
);
CREATE TABLE sessions (
  session_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(user_id),
  expires_at TEXT NOT NULL,
  revoked_at TEXT,
  developer_unlocked_at TEXT,
  PRIMARY KEY(session_id)
);
CREATE TABLE friendships (
  friendship_id INTEGER NOT NULL,
  requester_id INTEGER NOT NULL REFERENCES users(user_id),
  addressee_id INTEGER NOT NULL REFERENCES users(user_id),
  status TEXT NOT NULL,
  updated_at TEXT NOT NULL,
  PRIMARY KEY(friendship_id),
  CHECK(requester_id <> addressee_id)
);
CREATE TABLE blocks (
  blocker_id INTEGER NOT NULL REFERENCES users(user_id),
  blocked_id INTEGER NOT NULL REFERENCES users(user_id),
  PRIMARY KEY(blocker_id, blocked_id),
  CHECK(blocker_id <> blocked_id)
);
CREATE TABLE reports (
  report_id INTEGER NOT NULL,
  reporter_id INTEGER NOT NULL REFERENCES users(user_id),
  target_id INTEGER NOT NULL REFERENCES users(user_id),
  reason TEXT NOT NULL,
  status TEXT NOT NULL,
  PRIMARY KEY(report_id)
);
CREATE TABLE messages (
  message_id INTEGER NOT NULL,
  sender_id INTEGER NOT NULL REFERENCES users(user_id),
  recipient_id INTEGER NOT NULL REFERENCES users(user_id),
  body TEXT NOT NULL,
  sent_at TEXT NOT NULL,
  read_at TEXT,
  PRIMARY KEY(message_id)
);
CREATE TABLE notifications (
  notification_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(user_id),
  title TEXT NOT NULL,
  body TEXT NOT NULL,
  read_at TEXT,
  PRIMARY KEY(notification_id)
);
CREATE TABLE puzzles (
  puzzle_id INTEGER NOT NULL,
  start_fen TEXT NOT NULL,
  solution_line TEXT NOT NULL,
  PRIMARY KEY(puzzle_id)
);
CREATE TABLE puzzle_attempts (
  attempt_id INTEGER NOT NULL,
  user_id INTEGER NOT NULL REFERENCES users(user_id),
  puzzle_id INTEGER NOT NULL REFERENCES puzzles(puzzle_id),
  played_line TEXT NOT NULL,
  outcome TEXT NOT NULL,
  started_at TEXT NOT NULL,
  PRIMARY KEY(attempt_id)
);

CREATE UNIQUE INDEX one_friend_pair ON friendships(min(requester_id,addressee_id),max(requester_id,addressee_id));
CREATE INDEX inbox_time ON messages(recipient_id,sent_at);
-- Insert both seats first, then their game, in one transaction.
CREATE TRIGGER require_pair BEFORE INSERT ON games WHEN
 (SELECT count(*) FROM game_seats WHERE game_id=NEW.game_id)<>2
 BEGIN SELECT raise(ABORT,'Game requires White and Black seats'); END;
CREATE TRIGGER keep_pair BEFORE DELETE ON game_seats WHEN
 EXISTS(SELECT 1 FROM games WHERE game_id=OLD.game_id)
 BEGIN SELECT raise(ABORT,'Active game requires both seats'); END;
CREATE TRIGGER keep_seat_key BEFORE UPDATE OF game_id,color ON game_seats
 WHEN NEW.game_id<>OLD.game_id OR NEW.color<>OLD.color
 BEGIN SELECT raise(ABORT,'Seat key is immutable'); END;
CREATE VIEW player_profiles AS SELECT user_id,username,first_name,last_name,birth_date,
 CAST(strftime('%Y','now') AS INTEGER)-CAST(strftime('%Y',birth_date) AS INTEGER)
 -(strftime('%m-%d','now')<strftime('%m-%d',birth_date)) AS age FROM users;
CREATE VIEW account_seats AS SELECT game_id,color,clock_ms,user_id,rating_before,rating_after FROM game_seats WHERE seat_type='account';
CREATE VIEW ai_seats AS SELECT game_id,color,clock_ms,model_id FROM game_seats WHERE seat_type='ai';
CREATE VIEW guest_seats AS SELECT game_id,color,clock_ms,local_name FROM game_seats WHERE seat_type='guest';
CREATE VIEW played_models AS SELECT m.* FROM ai_models m WHERE EXISTS(SELECT 1 FROM ai_seats s WHERE s.model_id=m.model_id);
CREATE VIEW analyzing_models AS SELECT m.* FROM ai_models m WHERE EXISTS(SELECT 1 FROM analysis_runs r WHERE r.model_id=m.model_id);
CREATE VIEW active_models AS SELECT * FROM played_models UNION SELECT * FROM analyzing_models;
CREATE VIEW dual_role_models AS SELECT * FROM played_models INTERSECT SELECT * FROM analyzing_models;
CREATE VIEW seated_competitors AS SELECT 'account' AS source,user_id AS source_id FROM account_seats UNION SELECT 'ai',model_id FROM ai_seats;
CREATE VIEW challenge_terms AS SELECT DISTINCT sender_id,recipient_id,time_control_id FROM challenges;
