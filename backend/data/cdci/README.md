# C-DAC catalogue source files (not in git)

The importer reads these files from this folder:

| File | Contents |
|---|---|
| `demo_catalogue_joined.csv` | 1,200 brand records with product, supplier and generic fields |
| `comparison_groups.csv` | 300 comparison groups (4 brands each) |
| `README_SELECTION_REPORT.md` | Selection method, validation results and limitations (optional) |

They are derived from the C-DAC Common Drug Codes for India (CDCI) flat files. Their
redistribution terms are unclear, so they are **git-ignored and kept local**. Do not
commit them unless the licence is confirmed (questions: nrc-help@cdac.in).

## Providing the files

1. Obtain the files from the project owner.
2. Copy them into this folder (`backend/data/cdci/`).
3. Check the files are exactly the expected dataset. `manifest.json` in this folder is
   committed and holds each file's SHA-256, size and row count:

   ```powershell
   cd backend; .\.venv\Scripts\python.exe -m app.manifest check; cd ..
   ```

4. Validate, then import (the importer repeats the manifest check):

   ```powershell
   .\backend\scripts\import-catalogue.ps1 --dry-run
   .\backend\scripts\import-catalogue.ps1
   ```

You can also import from another location:
`... import-catalogue.ps1 --catalogue <path> --groups <path>`.
