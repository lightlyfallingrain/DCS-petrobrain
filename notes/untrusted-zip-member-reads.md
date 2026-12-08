# Untrusted zip-member reads

- A pre-read `ZipInfo.file_size` check does **not** bound memory against a decompression bomb: a
  header can lie small while the real compressed bytes on disk decompress to the real (large)
  size. `ZipFile.read(name)` is an unbounded (`n=-1`) read whose loop (`while not self._eof: buf +=
  self._read1(MAX_N)`) only stops once the decompressor reaches the *real* end of stream — it does
  not stop early just because the header under-declared `_left`. Measured live: a 100-byte-declared
  entry with a real 200–500 MB payload still fully decompressed into memory before `read()` raised
  `BadZipFile: Bad CRC-32` on the resulting mismatch (`tracemalloc` peak tracked the real size).
- The actual bound: read every untrusted member through `ZipFile.open(name).read(cap + 1)` instead
  of `ZipFile.read(name)`. The explicit bounded read passes `max_length=cap + 1` to the underlying
  zlib decompressor on each call, capping that call's *output* regardless of what the header
  claims. Keep the `file_size` pre-check too, as a cheap fast-path reject for the common, honest
  case (an attacker who declares the bomb's true size) — it is a necessary optimization, not a
  substitute for the capped read. (mission-interpreter/aircraft-layer, MI-B5, 2026-12-08.)
- Size `cap + 1`, not `cap`, when reading: it lets exactly-at-cap content pass while still catching
  over-cap content via a length check after the read, rather than silently truncating oversized
  content into looking like a success.
