# Basic Installation Guide

This document provides step-by-step instructions for setting up and running ft_wheel.

## Prerequisites

Before beginning the installation, ensure you have the following:

- Docker and Docker Compose installed
- Access to 42 API credentials with appropriate permissions
- Basic knowledge of command line operations

## Configuration

### Environment Setup

1. Copy the environment template to create your configuration file:

   ```bash
   cp .env.example .env
   ```
2. Edit the `.env` file with your specific values:

   ```bash
   vi .env
   ```

### Required Configuration Variables

#### Compose Stack

```env
COMPOSE_PROJECT_NAME=ft_wheel
POSTGRES_PASSWORD=your_password
```

These two are mandatory: without them, Docker Compose refuses to start, build included. `COMPOSE_PROJECT_NAME` names the stack, its containers (`ft_wheel-backend-1`) and its volumes (`ft_wheel_postgres-data`): use `ft_wheel`, or `ft_wheel-dev` for a development stack on the same machine. `FT_WHEEL_PORT` sets the port published on the host, `8200` by default.

#### OAuth Credentials

Configure your 42 API credentials in the `.env` file:

```env
OAUTH_UID=your_oauth_uid
OAUTH_SECRET=your_oauth_secret
```

**Note:** In the settings of the intra OAuth application, declare the redirect URI `<PUBLIC_URL>/login/oauth/callback`, one URI per line if several stacks share the application. ft_wheel builds the authorization URL itself.

**Important:** Your 42 API credentials must have appropriate permissions. For example, wallet jackpots require `Transaction Manager` rights. Refer to [REWARDS_OPTIONS](./REWARDS_OPTIONS.md) for detailed permission requirements.

#### Security Settings

Generate secure random strings for the following fields (recommended: 16-32 bytes base64 encoded):

```env
DJANGO_SECRET=1cpBPJ18yrPqFSiEM2i+WQ==
POSTGRES_PASSWORD=TX8G0qx11fW3aCSugpLqRQ==
```

#### Application Settings

- **PUBLIC_URL**: The URL users reach ft_wheel at, with its scheme and without a trailing slash. Defaults to `http://localhost:8200`.

  - Example: `https://ft_wheel.mydomain.org` or `http://localhost:8200`
  - Use `https://` behind a reverse proxy with SSL termination: the application itself does not handle HTTPS.
  - It may also end with a root path if ft_wheel is served under a subpath behind a reverse proxy, e.g. `https://mydomain.org/ft-wheel`. The proxy must forward the full path unchanged (no stripping) — ft_wheel applies the prefix itself to routing, redirects, and static files. `ALLOWED_HOSTS`/`CSRF_TRUSTED_ORIGINS` are derived from the host part only, never the path.
- **DEBUG** (True/False): Set to `False` for production environments. Use `True` only during development when frontend log access is needed.
- **ASK_CONSENT** (True/False): When set to `True`, new users will see a consent page on first login, warning about potential consequences such as TIG assignments.
- **SIMULATION** (True/False): When set to `True`, spins are **not** applied to the 42 Intra API and are marked as success directly. Use it to test the application without real-world consequences. Defaults to `False`. See [Advanced Configuration](./ADVANCED_CONFIGURATION.md#simulation-mode) for details.

## Deployment

### Starting the Application

Once your `.env` file is properly configured, start the application with:

```bash
make up
```

### Available Make Commands

The project includes a comprehensive Makefile with the following commands:

#### Docker Management

- `make up` - Start the project (detached mode)
- `make down` - Stop the project
- `make logs` - Display application logs
- `make re` - Perform full restart with cleanup (includes automatic backup)

#### Backup Management

- `make backup [folder]` - Save all Docker volumes in one archive, in `./backups` by default
- `make restore [file]` - Replace the volumes with an archive, the latest of `./backups` by default

#### Cleanup Operations

- `make clean` - Remove dangling Docker images
- `make fclean` - Perform comprehensive cleanup with automatic backup

### Continuous Deployment (GitLab CI)

The pipeline starts from a `vX.Y.Z` tag, and from a tag only: a `vX.Y.Z-dev` tag triggers nothing. It builds and pushes the backend image, `docker compose build` then `push`, then offers two **manual** deployments, one button each in the pipeline:

| Job | Compose project | GitLab environment | Runner |
| --- | --- | --- | --- |
| `deploy_dev` | `ft_wheel-dev` | `development` | `tutor-docker` |
| `deploy_prod` | `ft_wheel` | `production` | `tutor-docker-prod` |

The same tag therefore goes through development before production. A deployment only runs `docker compose pull` and `up`: it checks nothing.

No `.env` is written: the GitLab variables of the job's environment reach the job's environment, which Compose reads directly. `IMAGE_PREFIX`, `IMAGE_TAG` and `COMPOSE_PROJECT_NAME` are set by the pipeline, from `CI_REGISTRY_IMAGE` and the tag. In GitLab, **Settings > CI/CD > Variables**, declare:

- once per environment, with the `development` then `production` scope: `PUBLIC_URL`, `OAUTH_UID`, then `POSTGRES_PASSWORD`, `OAUTH_SECRET` and `DJANGO_SECRET` masked. On an existing stack, `POSTGRES_PASSWORD` must be the password the database volume was initialized with, since Postgres ignores a new one. The build job, which has no environment, gets a placeholder from the pipeline.
- if needed, per environment: `POSTGRES_DB`, `FT_WHEEL_PORT`, `DEBUG`, `ASK_CONSENT`, `SIMULATION`. Absent ones take the defaults of `docker-compose.yaml`.

**On the server, target a stack by its name**: `docker compose -p ft_wheel-dev ...` or `docker exec ft_wheel-dev-backend-1 ...`. Run outside of any `.env`, `docker compose` refuses to start instead of targeting the wrong stack.

### Branches and Versions

| Branch | Content | Usage |
| --- | --- | --- |
| `master` | The deployed version, default branch | Never receives a direct commit: fast-forwarded to the release branch at each tag |
| `release/vM.m` | A version line, `release/v1.0` for example, and all its fixes | Carries the `vM.m.p` tags |
| `vM.m-dev` | The same line, in development | **Starting point of every change** |
| `fix/my-fix`, `feat/my-feature` | A change in progress | Created from `vM.m-dev`, merged back with `git merge --no-ff`, then deleted |

A tag reads `vMajor.Minor.Patch`, followed or not by `-dev`. `v1.0.1` is a published version, set on `release/v1.0`, and starts the pipeline; `v1.0.1-dev` is a development state, set on `v1.0-dev`, and starts nothing. A **fix** increments the last digit and reaches `release/vM.m` by `git cherry-pick`, never by a merge. A **feature** increments the middle one, and opens `release/vM.(m+1)` and `vM.(m+1)-dev`.

## System Architecture

### Data Persistence

The application uses three Docker volumes for data persistence:

1. **postgres-data**

   - Contains all PostgreSQL databases including users, history, and application data
   - Mount point: `/var/lib/postgresql/data`
2. **saved-logs**

   - Stores application logs including jackpot logs, API request logs, and admin activity logs
   - Mount point: `/var/log/ft_wheel`
3. **wheel-configs**

   - Contains wheel configuration files and related data
   - Mount point: `/backend/django/data/wheel_configs`

### Backups

`make backup` saves the volumes of the stack named by `COMPOSE_PROJECT_NAME` in a single archive, `<project>_<YYYYMMDD_HHMMSS>.tar.gz`, one folder per volume. The stack is stopped meanwhile, since a running PostgreSQL gives no consistent copy, then started again if it was running: count a few seconds of downtime. `make fclean` takes one before deleting the volumes.

`make restore` requires the stack to be down, `make down`: a volume a container still uses cannot be replaced. It checks the archive, asks for confirmation, then recreates each volume the archive holds from it; the others are left untouched. Without a file, it takes the latest `<project>_*.tar.gz` of `./backups`. An archive from one stack restores into another, a production backup into `ft_wheel-dev` for example.

Archives hold user data: `backups/` is git-ignored, and they should not leave the servers.

### Security Management

Credentials (OAuth, Django secret key, database password) are passed to the containers as environment variables sourced from `.env` via `docker-compose.yaml`. `.env` is git-ignored and should never be committed — treat it as the single source of truth for secrets.

### Network Configuration

The backend and PostgreSQL communicate over the Compose project's default network, `<project>_default`. The database is not published on the host.

**Reverse Proxy Setup:** If you plan to use a reverse proxy, the backend application is accessible on port `FT_WHEEL_PORT`, `8200` by default.

## Next Steps

For advanced configuration options, initialization procedures, and detailed customization instructions, please refer to [ADVANCED_CONFIGURATION](./ADVANCED_CONFIGURATION.md).
