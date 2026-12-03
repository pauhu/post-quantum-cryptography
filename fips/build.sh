#!/usr/bin/env bash
# Build AWS-LC FIPS 4.0.0 from the exact source named in the Security Policy
# of CMVP certificate #5595, the way its section 11.1 says, then check it.
# Prints FIPS_MODULE=MET only when the hash, FIPS mode and version all match.
# Needs: curl, python3, cmake, make, nm, a C/C++ compiler, Go.
# Refuses to reuse an extracted tree: the Security Policy forbids source changes.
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
if [ -e "aws-lc-$COMMIT" ]; then
  echo "FIPS_MODULE=MISS reason=source_tree_exists dir=$OUT/aws-lc-$COMMIT (use an empty directory)"; exit 1
fi
python3 -I -m zipfile -e "$zip" .
src="$OUT/aws-lc-$COMMIT"

cmake -S "$src" -B "$src/build" -G "Unix Makefiles" -DFIPS=1 \
  -DCMAKE_BUILD_TYPE=RelWithDebInfo -DBUILD_SHARED_LIBS=1 >/dev/null
cmake --build "$src/build" --target crypto bssl -j"$(nproc)" >/dev/null

lib="$src/build/crypto/libcrypto.so"
isfips=$("$src/build/tool/bssl" isfips)
ver=$(python3 -I -c 'import ctypes,sys; f=ctypes.CDLL(sys.argv[1]).awslc_version_string; f.restype=ctypes.c_char_p; print(f().decode())' "$lib")
# Security Policy 11.1: nm on an application linked to the module shows U.
app="$OUT/version_app"
printf '%s\n' 'const char *awslc_version_string(void);' '#include <stdio.h>' \
  'int main(void){puts(awslc_version_string());return 0;}' > "$app.c"
cc -o "$app" "$app.c" -L"$src/build/crypto" -lcrypto -Wl,-rpath,"$src/build/crypto"
dyn=$(nm "$app" | awk '$NF=="awslc_version_string"{print $1}')
[ "$("$app")" = "AWS-LC FIPS 4.0.0" ] || dyn=run_mismatch
if [ "$isfips" = 1 ] && [ "$ver" = "AWS-LC FIPS 4.0.0" ] && [ "$dyn" = U ]; then
  echo "FIPS_MODULE=MET lib=$lib"
else
  echo "FIPS_MODULE=MISS isfips=$isfips version=$ver dynamic=$dyn"; exit 1
fi
