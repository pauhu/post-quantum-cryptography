#!/usr/bin/env bash
# Build AWS-LC FIPS 4.0.0 from the exact source named in the Security Policy
# of CMVP certificate #5595, the way its section 11.1 says, then check it.
# Prints FIPS_MODULE=MET only when the hash, FIPS mode and version all match.
# Needs: curl, python3, cmake, ninja or make, a C/C++ compiler, Go.
set -euo pipefail

COMMIT=1276fc7d9cd0f509000294e9657914c3a23e65d2
SHA256=33b5443d2213bfca45071b300daeb45decf13e3b46f726890b48d6267968f049
OUT=${1:-"$PWD/aws-lc-fips-4.0.0"}

mkdir -p "$OUT"
cd "$OUT"
zip="aws-lc-$COMMIT.zip"
[ -f "$zip" ] || curl -fsSL -o "$zip" "https://github.com/aws/aws-lc/archive/$COMMIT.zip"
got=$(sha256sum "$zip" | cut -d' ' -f1)
if [ "$got" != "$SHA256" ]; then
  echo "FIPS_MODULE=MISS reason=source_hash got=$got"; exit 1
fi
[ -d "aws-lc-$COMMIT" ] || python3 -I -m zipfile -e "$zip" .
src="$OUT/aws-lc-$COMMIT"

gen=()
command -v ninja >/dev/null && gen=(-GNinja)
cmake -S "$src" -B "$src/build" "${gen[@]}" -DFIPS=1 \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_SHARED_LIBS=1 >/dev/null
cmake --build "$src/build" --target crypto bssl >/dev/null

lib="$src/build/crypto/libcrypto.so"
isfips=$("$src/build/tool/bssl" isfips)
ver=$(python3 -I -c 'import ctypes,sys; f=ctypes.CDLL(sys.argv[1]).awslc_version_string; f.restype=ctypes.c_char_p; print(f().decode())' "$lib")
if [ "$isfips" = 1 ] && [ "$ver" = "AWS-LC FIPS 4.0.0" ]; then
  echo "FIPS_MODULE=MET lib=$lib"
else
  echo "FIPS_MODULE=MISS isfips=$isfips version=$ver"; exit 1
fi
