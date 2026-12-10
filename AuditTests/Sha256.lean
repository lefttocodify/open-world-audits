import AuditCore.Sha256

/-!
# Tests of SHA-256

The test vectors of FIPS 180-4, and the finding id that contract 4 works through by hand.
-/

namespace AuditTests.Sha256

open AuditCore

#guard Sha256.ofString "" ==
  "e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855"
#guard Sha256.ofString "abc" ==
  "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
#guard Sha256.ofString "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq" ==
  "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"
-- Exactly one block of padding after 55 and 56 bytes.
#guard Sha256.ofString (String.ofList (List.replicate 55 'a')) ==
  "9f4390f8d30c2dd92ec9f095b65e2b9ae9b0a925a5258e241c9f1e910f734318"
#guard Sha256.ofString (String.ofList (List.replicate 56 'a')) ==
  "b35439a4ac6f0948b6d6f9e3c6af0f5f590ce20f1bde7090ef7970686ec6738a"

-- The key of the confirmed finding in contract 4's example, and the start of its hash.
#guard (Sha256.ofString ("reference-to-repealed\n" ++
  "cited\tZZ\tZZ-A-2025-7\twage-act/5\t2026-07-01\ten\n" ++
  "citing\tZZ\tZZ-A-2025-7\twage-act/6\t2026-01-01\ten")).take 16 == "d7a5d9e02d35a753"

end AuditTests.Sha256
