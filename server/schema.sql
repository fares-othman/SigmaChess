create schema if not exists chess_app;
revoke all on schema chess_app from public;
create table if not exists chess_app.profiles(
 id uuid primary key references auth.users(id),
 name text not null, rating integer not null default 1000
);
create table if not exists chess_app.games(
 id uuid primary key, mode text not null check(mode in ('random','friend','ai')),
 white_id uuid not null references chess_app.profiles,
 black_id uuid references chess_app.profiles,
 state text not null check(state in ('waiting','playing','finished','cancelled')),
 code text unique, moves text[] not null default '{}', result text,
 created_at timestamptz not null default now(),
 check(white_id is distinct from black_id)
);
create index if not exists waiting_games on chess_app.games(mode,created_at) where state='waiting';
