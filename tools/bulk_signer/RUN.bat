@echo off
cd /d "%~dp0"
java -cp "custom-bulk-pdf-dsc-signer.jar;lib\DST_4.1.jar" com.auraiya.dsc.CustomBulkPdfSigner
pause
