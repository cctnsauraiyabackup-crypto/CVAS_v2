@echo off
cd /d "%~dp0"
"C:\Program Files\Java\jre1.8.0_172\bin\java.exe" -cp "custom-bulk-pdf-dsc-signer.jar;lib\DST_4.1.jar" com.auraiya.dsc.CustomBulkPdfSigner
pause
