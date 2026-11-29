# Release assets (local preparation only)

Application runtime version: **2.0**. No public release has been created.

| Candidate | Path | Notes |
|---|---|---|
| Flat source ZIP | `release/Weavien-Final-Source.zip` | Current workspace sources, root `app.py`, no build/runtime data. |
| Windows directory ZIP candidate | `release/Weavien-2.0-Windows-x64.zip` | Byte-for-byte content comparison against `dist/Weavien` passed for all 3,079 archived files. It is a copy under a corrected candidate filename; original v1.0.0 archive remains unchanged. The five runtime user-data files present in dist were absent from the archive and are not included. |
| Original Windows ZIP | `release/Weavien-v1.0.0-Windows-x64.zip` | Preserved unchanged; ZIP integrity passed. Its entries match the corresponding current dist entries. |
| Windows EXE | `dist/Weavien/Weavien.exe` | 21,579,684 bytes. The EXE alone is not a complete package; use the directory ZIP candidate. |

The current source runtime identifies itself as 2.0 and the archived EXE SHA matches the current dist EXE SHA. The executable has no embedded FileVersion/ProductVersion metadata. The Preview License remains in force. These files are not authorized for public distribution until licensing is resolved.
