#!/usr/bin/env bash
# Run Power ledger on Databricks from a Mac or Linux machine:
#   bash databricks/run.sh https://<your-workspace>.cloud.databricks.com
# It fetches the official Databricks CLI into .tools/, opens the browser for the login
# (no token is typed or saved in this folder), uploads the job and runs it.
set -euo pipefail
cd "$(dirname "$0")/.."
host="${1:?Give the address of your workspace, for example https://dbc-123.cloud.databricks.com}"
version=1.33.0

case "$(uname -s)-$(uname -m)" in
  Darwin-arm64)  build=darwin_arm64 sum=44c546e0209cb2ca71e34a7ac6c3e1bc683101ca25110a8695de72b998e49d8f ;;
  Darwin-x86_64) build=darwin_amd64 sum=33d899fbe7eebe1ae4205b2f16efd0de983bae3255de00663e1f904999753d3a ;;
  Linux-x86_64)  build=linux_amd64  sum=42d4eacce0fa5a1fe7a950286b6bf5b59d350c73980abebd1eaec76b8e0879f8 ;;
  *) echo "Install the Databricks CLI yourself, see https://docs.databricks.com/dev-tools/cli/install"; exit 1 ;;
esac

if [ ! -x .tools/databricks ]; then
  echo "1/5 Getting the Databricks CLI"
  mkdir -p .tools
  curl -fsSL -o .tools/cli.zip "https://github.com/databricks/cli/releases/download/v$version/databricks_cli_${version}_$build.zip"
  if command -v shasum >/dev/null; then found=$(shasum -a 256 .tools/cli.zip); else found=$(sha256sum .tools/cli.zip); fi
  [ "${found%% *}" = "$sum" ] || { echo "The download is damaged. Please start again."; rm .tools/cli.zip; exit 1; }
  unzip -qo .tools/cli.zip databricks -d .tools && rm .tools/cli.zip
fi
cli() { .tools/databricks --profile power-ledger "$@"; }

echo "2/5 Login: your browser opens, please confirm there"
cli current-user me >/dev/null 2>&1 || .tools/databricks auth login --host "$host" --profile power-ledger

echo "3/5 Getting the newest data"
git fetch -q origin data
mkdir -p data/raw
git archive FETCH_HEAD data/raw | tar x

echo "4/5 Uploading the job"
BUNDLE_VAR_warehouse_id=$(cli warehouses list --output json | grep -m1 '"id"' | cut -d'"' -f4)
[ -n "$BUNDLE_VAR_warehouse_id" ] || { echo "No SQL warehouse found in the workspace."; exit 1; }
export BUNDLE_VAR_warehouse_id
cli bundle deploy

echo "5/5 Running it: load, build, test, publish"
cli bundle run power_ledger
