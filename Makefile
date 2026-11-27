# ========================
# ft_wheel Project Makefile
# ========================

BACKUP_DIR = ./backups

# make backup [folder], make restore [file]: the word after the target is its argument
ifneq ($(filter backup restore,$(firstword $(MAKECMDGOALS))),)
ARG := $(word 2,$(MAKECMDGOALS))
ifneq ($(ARG),)
$(eval .PHONY: $(ARG))
$(eval $(ARG):;@:)
endif
endif

# ------------------------
# Default rules
# ------------------------

all: up

help:
	@echo "🎡 ft_wheel Project Commands:"
	@echo ""
	@echo "  📦 Docker Management:"
	@echo "    up              Start the project (build images locally)"
	@echo "    down            Stop the project"
	@echo "    logs            Show logs"
	@echo "    re              Full restart & cleaning (with backup)"
	@echo ""
	@echo "  💾 Backups:"
	@echo "    backup [folder] Save all volumes in one archive (default folder: $(BACKUP_DIR))"
	@echo "    restore [file]  Replace the volumes with an archive (default: latest in $(BACKUP_DIR))"
	@echo ""
	@echo "  🧹 Cleanup:"
	@echo "    clean           Remove dangling images"
	@echo "    fclean          Full cleanup with backup"
	@echo ""

.env:
	@echo "⚠️  You must fill the .env file before running 'make up'."

up: .env
	@echo "🚀 Starting project with Docker Compose..."
	docker compose up --build -d

down:
	@echo "🛑 Stopping project..."
	docker compose down

logs:
	@echo "📜 Showing logs..."
	docker compose logs -f

# ------------------------
# Backups
# ------------------------

# One archive per backup, one top-level folder per volume. The stack is
# stopped meanwhile, a running Postgres giving no consistent copy, then
# started again if it was running. The archive is handed to the caller; the
# chown fails harmlessly under userns-remap, where it is already theirs.
backup:
	@set -e; \
	docker compose config -q; \
	project=$$(docker compose config | sed -n 's/^name: //p'); \
	mounts=""; \
	for v in $$(docker compose config --volumes | sort); do \
		if docker volume inspect "$${project}_$$v" >/dev/null 2>&1; then \
			mounts="$$mounts -v $${project}_$$v:/volumes/$$v:ro"; \
		fi; \
	done; \
	if [ -z "$$mounts" ]; then echo "⚠️  No volume for $$project, nothing to back up"; exit 0; fi; \
	dir="$(or $(ARG),$(BACKUP_DIR))"; \
	mkdir -p "$$dir"; \
	file="$${project}_$$(date +%Y%m%d_%H%M%S).tar.gz"; \
	running=$$(docker compose ps -q --status running); \
	trap '[ -z "$$running" ] || docker compose start' EXIT; \
	[ -z "$$running" ] || docker compose stop; \
	docker run --rm $$mounts -v "$$(cd "$$dir" && pwd)":/backup busybox \
		sh -ec 'tar czf "/backup/$$1" -C /volumes .; chown "$$2" "/backup/$$1" 2>/dev/null || :' \
		sh "$$file" "$$(id -u):$$(id -g)"; \
	echo "✅ Backup saved: $$dir/$$file"

# Restores the volumes the archive holds, the others left untouched. The
# stack must be down: a volume a container still uses cannot be replaced.
restore:
	@set -e; \
	docker compose config -q; \
	project=$$(docker compose config | sed -n 's/^name: //p'); \
	file="$(ARG)"; \
	[ -n "$$file" ] || file=$$(ls "$(BACKUP_DIR)/$${project}_"*.tar.gz 2>/dev/null | sort | tail -n1); \
	[ -n "$$file" ] || { echo "❌ No $${project}_*.tar.gz in $(BACKUP_DIR)"; exit 1; }; \
	[ -f "$$file" ] || { echo "❌ $$file not found"; exit 1; }; \
	[ -z "$$(docker compose ps -aq)" ] || { echo "❌ $$project has containers, run 'make down' first"; exit 1; }; \
	content=$$(tar tzf "$$file") || { echo "❌ $$file is not a readable archive"; exit 1; }; \
	volumes=""; mounts=""; \
	for v in $$(docker compose config --volumes | sort); do \
		if printf '%s\n' "$$content" | grep -q "^\./$$v/"; then \
			volumes="$$volumes $$v"; \
			mounts="$$mounts -v $${project}_$$v:/volumes/$$v"; \
		else \
			echo " -> $$v not in the archive, left untouched"; \
		fi; \
	done; \
	[ -n "$$volumes" ] || { echo "❌ $$file holds none of the volumes of $$project"; exit 1; }; \
	printf "⚠️  Replace%s of %s with %s? [y/N] " "$$volumes" "$$project" "$$file"; \
	read answer; [ "$$answer" = y ] || { echo "Aborted"; exit 1; }; \
	for v in $$volumes; do \
		if docker volume inspect "$${project}_$$v" >/dev/null 2>&1; then \
			docker volume rm "$${project}_$$v" >/dev/null; \
		fi; \
		docker volume create --label com.docker.compose.project="$$project" \
			--label com.docker.compose.volume="$$v" "$${project}_$$v" >/dev/null; \
	done; \
	docker run --rm $$mounts -v "$$(cd "$$(dirname "$$file")" && pwd)":/backup:ro busybox \
		tar xzf "/backup/$$(basename "$$file")" -C /volumes; \
	echo "✅ Restored$$volumes from $$file"

# ------------------------
# Cleanup
# ------------------------

clean: down
	@echo "🧹 Removing dangling images..."
	docker image prune -f

fclean:
	@echo "⚠️ Full cleanup with backup"
	$(MAKE) backup
	@echo "🔥 Removing containers, images, and volumes..."
	docker compose down --rmi all -v

re: fclean all
