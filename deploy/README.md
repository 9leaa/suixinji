# Console-only deployment

Six services: API, adaptive worker, outbox relay, scheduler, PostgreSQL/pgvector, Redis.
No Feishu receiver. Only API is bound to host loopback port 18080; Nginx provides HTTPS.

Copy compose.yml to /opt/suixinji/compose.yml. Keep /opt/suixinji/app.env and .env
mode 600 and out of Git. app.env contains application/model configuration; .env contains
APP_IMAGE, POSTGRES_PASSWORD and REDIS_PASSWORD. Use fresh database credentials,
accounts authentication, registration=false, Secure cookies, and automatic consolidation=false.
Application files under ./data and named database volumes survive container replacement.

Build an immutable image from a clean git archive; record commit and image digest.
Run `docker compose up -d postgres redis`, then
`docker compose run --rm --no-deps api alembic upgrade head` before starting application roles.
Run the account CLI inside API with --env-file pointing to an explicitly selected config.
Create one administrator; never reuse local test credentials.
Verify login, private chat, record/recall, forbidden admin access and worker completion
before routing Nginx to 127.0.0.1:18080. Preserve the IP certificate's HTTP ACME location.

For an application rollback set APP_IMAGE to the previous image and recreate app services.
Do not run `docker compose down -v`. Back up PostgreSQL with pg_dump and ./data daily.
A same-host backup is not disaster recovery; copy encrypted backups off-host separately.
