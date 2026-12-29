create table runs (
  id bigint generated always as identity primary key,
  time text, prospect text, company text, status text, details text
);
-- blocks public access; the app uses the secret key, which bypasses this
alter table runs enable row level security;