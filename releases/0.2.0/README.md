# Fault Evidence Bench 0.2.0 source delivery

Author/Maintainer: [Pouria Jamali](https://github.com/pouriajamali).

Verify SHA256SUMS, extract the source ZIP into a writable directory and follow its README. SOURCE-MANIFEST.json binds every source file to the source commit/tree. REPRODUCTION.json records 44 fresh-extraction tests, actual CMP-01/03/04 gates, nine CLI checks and 384 fresh real replays. No Git checkout, model or network account is needed for core reproduction. Windows x64, CPython 3.13+ and .NET 10 runtime are required. Model and native runtime installers are not bundled.

The package source commit differs from the outer delivery commit containing this archive. The safe version branch preserves main and its separately added exploratory example. No CI is run. Independent external use and production remain unobserved.
