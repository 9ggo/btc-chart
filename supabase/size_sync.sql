-- 크기별 CVD 기록을 기기끼리 이어 붙이기 (SQL Editor에 통째로 붙여넣고 Run, 한 번만. 다시 실행해도 됨)
-- 사용자·분마다 한 줄. 같은 분을 여러 기기가 올리면 합계(s)가 큰 쪽(더 완전한 기록)만 남김

create table if not exists public.size_min (
  user_id uuid not null default auth.uid() references auth.users(id) on delete cascade,
  t bigint not null,                 -- 분 시각(ms)
  v jsonb not null,                  -- 24칸 [선물 매수×6, 선물 매도×6, 현물 매수×6, 현물 매도×6]
  s bigint not null default 0,       -- 24칸 합계 (클수록 더 완전한 기록)
  updated_at timestamptz not null default now(),
  primary key (user_id, t)
);
create index if not exists size_min_upd on public.size_min (user_id, updated_at);

alter table public.size_min enable row level security;
grant select, insert, update, delete on public.size_min to authenticated;

drop policy if exists "own rows" on public.size_min;
create policy "own rows" on public.size_min
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- 이미 있는 분을 더 작은 합계로 덮으려 하면 건너뜀. 저장 시각은 서버 시계
create or replace function public.size_min_keep() returns trigger
language plpgsql as $$
begin
  if tg_op = 'UPDATE' and old.s >= new.s then return null; end if;
  new.updated_at := now();
  return new;
end $$;
drop trigger if exists size_min_keep on public.size_min;
create trigger size_min_keep before insert or update on public.size_min
  for each row execute function public.size_min_keep();
