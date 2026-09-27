# ~/.bashrc — docker compose shortcut for the license platform.
#
# `docker compose` only reads .env by default, never .env.production, so every
# invocation needs --env-file or the `:?` guards abort with a blank-password
# error that looks like a broken stack rather than a missing flag. The flag was
# missed three times in one session, which is enough reason to stop typing it.

dcprod() {
  docker compose \
    -f docker-compose.prod.yml \
    --env-file .env.production \
    "$@"
}

# Run it from anywhere, not just the deploy/ directory. Resolve the deploy path
# relative to this file's location so `cd` elsewhere does not break it.
_dcprod_dir() {
  # shellcheck disable=SC2154
  if [ -n "${BASH_SOURCE[0]:-}" ]; then
    dirname "$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)/deploy"
  else
    echo "$HOME/fi-prod/deploy"
  fi
}

# Usage: dcy <compose-subcommand> [args...]
#   dcy up -d
#   dcy logs db
#   dcy exec api python scripts/seed_admin.py
dcy() {
  local dir; dir="$(_dcprod_dir)"
  ( cd "$dir" && dcprod "$@" )
}
