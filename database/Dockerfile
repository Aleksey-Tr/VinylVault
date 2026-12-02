FROM postgres:18

ENV POSTGRES_DB=vinylvault

COPY init.sql       /docker-entrypoint-initdb.d/01-init.sql
COPY seed.sql       /docker-entrypoint-initdb.d/02-seed.sql
COPY triggers.sql   /docker-entrypoint-initdb.d/03-triggers.sql
COPY procedures.sql /docker-entrypoint-initdb.d/04-procedures.sql
COPY views.sql      /docker-entrypoint-initdb.d/05-views.sql
COPY audit.sql      /docker-entrypoint-initdb.d/06-audit.sql
COPY roles.sql          /docker-entrypoint-initdb.d/07-roles.sql
COPY login.sql          /docker-entrypoint-initdb.d/08-login.sql
COPY demo_logins.sql    /docker-entrypoint-initdb.d/09-demo-logins.sql
COPY audit_access.sql   /docker-entrypoint-initdb.d/10-audit-access.sql
