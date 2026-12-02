-- btc-chart 계정 동기화용 Supabase 설정 (SQL Editor에 통째로 붙여넣고 Run, 한 번만)
-- 사용자마다 한 줄: 'btc…' 설정 전체를 data(jsonb)에 저장. RLS로 본인 줄만 읽고 쓸 수 있음

create table if not exists public.settings (
  user_id uuid primary key default auth.uid() references auth.users(id) on delete cascade,
  data jsonb not null default '{}'::jsonb,
  updated_at timestamptz not null default now()
);

alter table public.settings enable row level security;
-- 새 프로젝트는 테이블 권한이 자동으로 안 붙을 수 있음: 로그인한 사용자에게만 허용 (anon은 권한 없음)
grant select, insert, update, delete on public.settings to authenticated;

drop policy if exists "own row" on public.settings;
create policy "own row" on public.settings
  for all to authenticated
  using (auth.uid() = user_id)
  with check (auth.uid() = user_id);

-- 저장 시각은 서버 시계로 (기기마다 시계가 달라도 비교가 맞도록)
create or replace function public.settings_touch() returns trigger
language plpgsql as $$ begin new.updated_at := now(); return new; end $$;
drop trigger if exists settings_touch on public.settings;
create trigger settings_touch before insert or update on public.settings
  for each row execute function public.settings_touch();

-- 앱 안에서 계정 삭제 (앱스토어 필수). 본인 계정만 지움, 설정 줄은 cascade로 같이 지워짐
create or replace function public.delete_me() returns void
language sql security definer set search_path = '' as $$
  delete from auth.users where id = auth.uid();
$$;
revoke all on function public.delete_me() from public, anon;
grant execute on function public.delete_me() to authenticated;
