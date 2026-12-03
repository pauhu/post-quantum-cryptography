"""ML-KEM-1024 and ML-DSA-87 through the AWS-LC FIPS 4.0.0 module (CMVP #5595).

The module is built from the exact source the certificate's Security Policy
names (fips/build.sh). This binding refuses to load any other version or a
library not in FIPS mode, and raises NotApproved if the module's own service
indicator says a call was not an approved service.

Certificate coverage applies on the operating environments the certificate
lists. On any other platform the code is the validated source but the
platform is outside the certificate; see fips/README.md.
"""
import ctypes
import os

VALIDATED_VERSION = "AWS-LC FIPS 4.0.0"
NID_KEM, NID_MLKEM1024 = 970, 990
NID_PQDSA, NID_MLDSA87 = 993, 996


class FipsModuleError(RuntimeError):
    pass


class NotApproved(FipsModuleError):
    pass


class Module:
    def __init__(self, path, expected_version=VALIDATED_VERSION):
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            raise FipsModuleError(f"module library not found: {path}")
        lib = ctypes.CDLL(path)
        self._lib = lib
        P, S, I, U64 = ctypes.c_void_p, ctypes.c_size_t, ctypes.c_int, ctypes.c_uint64
        sig = {
            "awslc_version_string": ([], ctypes.c_char_p),
            "FIPS_mode": ([], I),
            "FIPS_service_indicator_before_call": ([], U64),
            "FIPS_service_indicator_after_call": ([], U64),
            "EVP_PKEY_CTX_new_id": ([I, P], P),
            "EVP_PKEY_CTX_new": ([P, P], P),
            "EVP_PKEY_CTX_free": ([P], None),
            "EVP_PKEY_free": ([P], None),
            "EVP_PKEY_keygen_init": ([P], I),
            "EVP_PKEY_keygen": ([P, ctypes.POINTER(P)], I),
            "EVP_PKEY_CTX_kem_set_params": ([P, I], I),
            "EVP_PKEY_CTX_pqdsa_set_params": ([P, I], I),
            "EVP_PKEY_get_raw_public_key": ([P, P, ctypes.POINTER(S)], I),
            "EVP_PKEY_get_raw_private_key": ([P, P, ctypes.POINTER(S)], I),
            "EVP_PKEY_kem_new_raw_public_key": ([I, P, S], P),
            "EVP_PKEY_kem_new_raw_secret_key": ([I, P, S], P),
            "EVP_PKEY_pqdsa_new_raw_public_key": ([I, P, S], P),
            "EVP_PKEY_pqdsa_new_raw_private_key": ([I, P, S], P),
            "EVP_PKEY_encapsulate": ([P, P, ctypes.POINTER(S), P, ctypes.POINTER(S)], I),
            "EVP_PKEY_decapsulate": ([P, P, ctypes.POINTER(S), P, S], I),
            "EVP_MD_CTX_new": ([], P),
            "EVP_MD_CTX_free": ([P], None),
            "EVP_DigestSignInit": ([P, P, P, P, P], I),
            "EVP_DigestVerifyInit": ([P, P, P, P, P], I),
            "EVP_DigestSign": ([P, P, ctypes.POINTER(S), P, S], I),
            "EVP_DigestVerify": ([P, P, S, P, S], I),
        }
        for name, (args, res) in sig.items():
            try:
                fn = getattr(lib, name)
            except AttributeError as e:
                raise FipsModuleError(f"symbol missing: {name}") from e
            fn.argtypes, fn.restype = args, res
        self.version = lib.awslc_version_string().decode()
        if self.version != expected_version:
            raise FipsModuleError(f"version {self.version!r}, expected {expected_version!r}")
        self.fips_mode = lib.FIPS_mode() == 1
        if not self.fips_mode:
            raise FipsModuleError("module is not in FIPS mode")

    def _approved(self, fn, *args):
        # A failed call never returns a result: callers raise on rc != 1, except
        # verify, where rc 0 means "signature invalid" and gives False.
        before = self._lib.FIPS_service_indicator_before_call()
        rc = fn(*args)
        after = self._lib.FIPS_service_indicator_after_call()
        if rc == 1 and before == after:
            raise NotApproved(f"{fn.__name__} ran outside approved mode")
        return rc

    def _check(self, ok, what):
        if not ok:
            raise FipsModuleError(f"{what} failed")

    def _raw(self, pkey, private):
        L = self._lib
        get = L.EVP_PKEY_get_raw_private_key if private else L.EVP_PKEY_get_raw_public_key
        n = ctypes.c_size_t(0)
        self._check(get(pkey, None, ctypes.byref(n)), "raw key length")
        buf = ctypes.create_string_buffer(n.value)
        self._check(get(pkey, buf, ctypes.byref(n)), "raw key export")
        return buf.raw[: n.value]

    def _keygen(self, pkey_type, set_params, nid):
        L = self._lib
        ctx = L.EVP_PKEY_CTX_new_id(pkey_type, None)
        self._check(ctx, "context")
        pkey = ctypes.c_void_p()
        try:
            self._check(set_params(ctx, nid) == 1, "set parameters")
            self._check(L.EVP_PKEY_keygen_init(ctx) == 1, "keygen init")
            self._check(self._approved(L.EVP_PKEY_keygen, ctx, ctypes.byref(pkey)) == 1, "keygen")
            return self._raw(pkey, False), self._raw(pkey, True)
        finally:
            if pkey:
                L.EVP_PKEY_free(pkey)
            L.EVP_PKEY_CTX_free(ctx)

    def _with_key(self, new_raw, nid, key, use):
        L = self._lib
        pkey = new_raw(nid, key, len(key))
        self._check(pkey, "key import")
        try:
            return use(pkey)
        finally:
            L.EVP_PKEY_free(pkey)

    # ML-KEM-1024 (FIPS 203)
    def mlkem1024_keygen(self):
        return self._keygen(NID_KEM, self._lib.EVP_PKEY_CTX_kem_set_params, NID_MLKEM1024)

    def mlkem1024_encaps(self, pk):
        L = self._lib

        def use(pkey):
            ctx = L.EVP_PKEY_CTX_new(pkey, None)
            self._check(ctx, "context")
            try:
                cl, sl = ctypes.c_size_t(0), ctypes.c_size_t(0)
                self._check(L.EVP_PKEY_encapsulate(ctx, None, ctypes.byref(cl), None, ctypes.byref(sl)) == 1, "encaps length")
                ct, ss = ctypes.create_string_buffer(cl.value), ctypes.create_string_buffer(sl.value)
                self._check(self._approved(L.EVP_PKEY_encapsulate, ctx, ct, ctypes.byref(cl), ss, ctypes.byref(sl)) == 1, "encaps")
                return ct.raw[: cl.value], ss.raw[: sl.value]
            finally:
                L.EVP_PKEY_CTX_free(ctx)

        return self._with_key(L.EVP_PKEY_kem_new_raw_public_key, NID_MLKEM1024, pk, use)

    def mlkem1024_decaps(self, sk, ct):
        L = self._lib

        def use(pkey):
            ctx = L.EVP_PKEY_CTX_new(pkey, None)
            self._check(ctx, "context")
            try:
                sl = ctypes.c_size_t(32)
                ss = ctypes.create_string_buffer(32)
                self._check(self._approved(L.EVP_PKEY_decapsulate, ctx, ss, ctypes.byref(sl), ct, len(ct)) == 1, "decaps")
                return ss.raw[: sl.value]
            finally:
                L.EVP_PKEY_CTX_free(ctx)

        return self._with_key(L.EVP_PKEY_kem_new_raw_secret_key, NID_MLKEM1024, sk, use)

    # ML-DSA-87 (FIPS 204), pure mode, empty context
    def mldsa87_keygen(self):
        return self._keygen(NID_PQDSA, self._lib.EVP_PKEY_CTX_pqdsa_set_params, NID_MLDSA87)

    def _digest(self, pkey, sign, msg, sig=b""):
        L = self._lib
        mctx = L.EVP_MD_CTX_new()
        self._check(mctx, "digest context")
        try:
            if sign:
                self._check(L.EVP_DigestSignInit(mctx, None, None, None, pkey) == 1, "sign init")
                n = ctypes.c_size_t(0)
                self._check(L.EVP_DigestSign(mctx, None, ctypes.byref(n), msg, len(msg)) == 1, "sign length")
                out = ctypes.create_string_buffer(n.value)
                self._check(self._approved(L.EVP_DigestSign, mctx, out, ctypes.byref(n), msg, len(msg)) == 1, "sign")
                return out.raw[: n.value]
            self._check(L.EVP_DigestVerifyInit(mctx, None, None, None, pkey) == 1, "verify init")
            return self._approved(L.EVP_DigestVerify, mctx, sig, len(sig), msg, len(msg)) == 1
        finally:
            L.EVP_MD_CTX_free(mctx)

    def mldsa87_sign(self, sk, msg):
        L = self._lib
        return self._with_key(L.EVP_PKEY_pqdsa_new_raw_private_key, NID_MLDSA87, sk,
                              lambda k: self._digest(k, True, msg))

    def mldsa87_verify(self, pk, msg, sig):
        L = self._lib
        return self._with_key(L.EVP_PKEY_pqdsa_new_raw_public_key, NID_MLDSA87, pk,
                              lambda k: self._digest(k, False, msg, sig))
