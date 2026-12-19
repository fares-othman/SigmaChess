CREATE TABLE IF NOT EXISTS game_messages (
  message_id BIGINT NOT NULL AUTO_INCREMENT PRIMARY KEY,
  game_id CHAR(36) NOT NULL,
  sender_id BIGINT NOT NULL,
  body VARCHAR(1000) NOT NULL,
  sent_at DATETIME(3) NOT NULL,
  INDEX game_chat_page(game_id,message_id),
  FOREIGN KEY (game_id,sender_id) REFERENCES game_seats(game_id,user_id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
