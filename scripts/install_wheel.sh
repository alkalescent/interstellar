#!/bin/bash
# Waits for one version's wheel on PyPI or TestPyPI, checks it, and installs it.
# Usage: bash scripts/install_wheel.sh pypi|testpypi NAME VERSION

set -eu

INDEX="$1"
NAME="$2"
VERSION="$3"
case "$INDEX" in
  pypi) SITE=pypi.org FILES=files.pythonhosted.org ;;
  testpypi) SITE=test.pypi.org FILES=test-files.pythonhosted.org ;;
  *) echo "Unknown index: $INDEX"; exit 1 ;;
esac
MAX_ATTEMPTS=40
SLEEP_SECONDS=15
DIST=$(mktemp -d)
RELEASE_JSON="$DIST/release.json"

# Read this version's own JSON page instead of the project's simple index. The
# CDN can serve a simple index from before the upload for over 10 minutes: pull
# request and release runs on 2026-11-25 saw one such page on all 40 attempts.
# The caller is the first to request its version's page, after the upload, so no
# edge holds an older copy of it. Only a 404 is retried; any other status fails
# at once.
# curl itself repeats a dropped connection, which --retry alone does not.
for i in $(seq 1 $MAX_ATTEMPTS); do
  STATUS=$(curl -sS --retry 3 --retry-all-errors -o "$RELEASE_JSON" -w '%{http_code}' \
    "https://${SITE}/pypi/${NAME}/${VERSION}/json")
  if [ "$STATUS" = 200 ]; then
    echo "Found ${NAME} ${VERSION} on attempt $i"
    break
  fi
  if [ "$STATUS" != 404 ]; then
    echo "${SITE} returned HTTP $STATUS for ${NAME} ${VERSION}"
    exit 1
  fi
  if [ "$i" = "$MAX_ATTEMPTS" ]; then
    echo "Timed out after $((MAX_ATTEMPTS * SLEEP_SECONDS)) seconds"
    exit 1
  fi
  echo "Attempt $i/$MAX_ATTEMPTS: not on ${SITE} yet, waiting ${SLEEP_SECONDS}s..."
  sleep $SLEEP_SECONDS
done

# The page lists one wheel. Check its SHA-256 before the install.
WHEEL_INFO=$(jq -er '[.urls[] | select(.packagetype == "bdist_wheel")]
  | if length == 1 then .[0] | "\(.url) \(.digests.sha256)"
    else error("expected one wheel, found \(length)") end' "$RELEASE_JSON")
read -r URL SHA256 <<< "$WHEEL_INFO"
case "$URL" in
  "https://${FILES}/packages/"*) ;;
  *) echo "Unexpected wheel URL: $URL"; exit 1 ;;
esac
WHEEL="$DIST/${URL##*/}"
curl -fsSL --retry 3 --retry-all-errors -o "$WHEEL" "$URL"
echo "$SHA256  $WHEEL" | sha256sum -c -

if [ "$INDEX" = pypi ]; then
  # With its dependencies, as a user's install takes them
  pip install "$WHEEL"
else
  # Alone, from a local directory so pip still matches the name and version.
  # The caller installs the dependencies from PyPI first.
  pip install --no-deps --no-index --find-links "$DIST" "${NAME}==${VERSION}"
fi
