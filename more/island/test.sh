#!/bin/sh
set -eu
cd "$(dirname "$0")"
build=$(mktemp -d)
trap 'rm -rf "$build"' EXIT
swiftc DataModels.swift ResonanceEngine.swift main.swift -o "$build/island"
"$build/island"
